#![no_std]
#![no_main]

use core::{arch::asm, panic::PanicInfo, ptr, slice};
mod firmware_pci;
#[cfg(feature="vm-test")]mod vm_dma;
#[cfg(feature="vm-test")]mod vm_paging;
use optycore_native::{conventional_pages, dot_i8, generate_transitions, generation_budget};

type Status = usize;
const SUCCESS: Status = 0;
const INVALID_PARAMETER: Status = (1usize << (usize::BITS - 1)) | 2;
const MAP_CAPACITY: usize = 128 * 1024;

#[repr(C)]
struct Header { signature: u64, revision: u32, size: u32, crc: u32, reserved: u32 }
#[repr(C)]
struct BootServices {
    header: Header,
    before_get_memory_map: [usize; 4],
    get_memory_map: unsafe extern "efiapi" fn(*mut usize, *mut u8, *mut usize, *mut usize, *mut u32) -> Status,
    before_exit_boot_services: [usize; 21],
    exit_boot_services: unsafe extern "efiapi" fn(usize, usize) -> Status,
}
#[repr(C)]
pub struct SystemTable {
    header: Header,
    vendor: usize,
    revision: u32,
    console_in_handle: usize,
    console_in: usize,
    console_out_handle: usize,
    console_out: usize,
    stderr_handle: usize,
    stderr: usize,
    runtime: usize,
    boot: *const BootServices,
    table_count:usize,
    config_tables:*const ConfigTable,
}
#[repr(C)]
struct ConfigTable{guid:[u8;16],pointer:usize}
const ACPI_GUID:[u8;16]=[0x71,0xe8,0x68,0x88,0xf1,0xe4,0xd3,0x11,0xbc,0x22,0x00,0x80,0xc7,0x3c,0x88,0x81];
const _:()=assert!(core::mem::offset_of!(SystemTable,config_tables)==112);
fn acpi_pointer(table:*const SystemTable)->Option<usize>{
    let (n,p)=unsafe{((*table).table_count,(*table).config_tables)};
    if n>1024||p.is_null(){return None;}
    let entries=unsafe{slice::from_raw_parts(p,n)};
    Some(entries.iter().find(|t|t.guid==ACPI_GUID)?.pointer)
}
// Firmware identity mappings are still in use. Only read ACPI reclaim/NVS
// ranges from the captured map; never dereference arbitrary MMIO addresses.
fn acpi_bytes(map:&[u8],stride:usize,address:u64,n:usize)->Option<&[u8]>{
    if address==0||stride<40||n==0||address.checked_add(n as u64)?>usize::MAX as u64{return None;}
    for d in map.chunks_exact(stride){
        let kind=u32::from_le_bytes(d[..4].try_into().ok()?);
        if kind!=9&&kind!=10{continue;}
        let start=u64::from_le_bytes(d[8..16].try_into().ok()?);
        let pages=u64::from_le_bytes(d[24..32].try_into().ok()?);
        let end=start.checked_add(pages.checked_mul(4096)?)?;
        if start<=address&&address.checked_add(n as u64)?<=end{
            return Some(unsafe{slice::from_raw_parts(address as *const u8,n)});
        }
    }None
}
fn discover_iommu(map:&[u8],stride:usize,rsdp:usize)->Option<(usize,Option<u64>)>{
    use optycore_native::iommu::*;
    let root=acpi_bytes(map,stride,rsdp as u64,36)?;
    let address=xsdt_address(root)?;
    let n=sdt_len(acpi_bytes(map,stride,address,36)?)?;
    let table=acpi_bytes(map,stride,address,n)?;
    let mut count=0usize;let mut intel=None;
    for addr in xsdt_entries(table)?{
        let Some(header)=acpi_bytes(map,stride,addr,36)else{continue;};
        if &header[..4]!=b"DMAR"&&&header[..4]!=b"IVRS"{continue;}
        let Some(len)=sdt_len(header)else{continue;};
        let Some(data)=acpi_bytes(map,stride,addr,len)else{continue;};
        count+=units(data,|u|match u.vendor{Vendor::Intel=>{serial("NATIVE_DMAR_UNIT\r\n");intel=Some(u.register_base);},Vendor::Amd=>serial("NATIVE_IVRS_UNIT\r\n")})?;
    }
    Some((count,intel))
}
fn memory_policy_smoke(first:u64)->bool{
    use optycore_native::accelerator_memory::*;
    let Ok(mut v)=Vram::<8>::new(16*1024*1024*1024,256*1024*1024)else{return false;};
    let Ok(a)=v.reserve(1,1024*1024,65536)else{return false;};
    let Ok(b)=v.reserve(2,8192,PAGE)else{return false;};
    if a.offset==b.offset||v.release(2,a).is_ok()||v.release(1,a).is_err(){return false;}
    let requester=Requester{segment:0,bus:1,slot:0,function:0};
    let Ok(mut d)=DmaDomain::<4>::new(requester,1,39)else{return false;};
    let p=Pinned{owner:1,physical:first,len:4*PAGE};
    let Ok(mapping)=d.plan(p,0x100000,4*PAGE,Permission::DeviceRead)else{return false;};
    if d.hardware_dma_enabled()||d.plan(p,0x100000,4*PAGE,Permission::DeviceWrite).is_ok(){return false;}
    d.unplan(requester,mapping).is_ok()
}
const _: () = assert!(core::mem::offset_of!(SystemTable, boot) == 96);
const _: () = assert!(core::mem::offset_of!(BootServices, get_memory_map) == 56);
const _: () = assert!(core::mem::offset_of!(BootServices, exit_boot_services) == 232);
#[repr(align(16))]
struct MapBuffer([u8; MAP_CAPACITY]);
static mut MAP: MapBuffer = MapBuffer([0; MAP_CAPACITY]);

unsafe fn outb(port: u16, value: u8) {
    asm!("out dx, al", in("dx") port, in("al") value, options(nomem, nostack, preserves_flags));
}
unsafe fn inb(port: u16) -> u8 {
    let value: u8;
    asm!("in al, dx", in("dx") port, out("al") value, options(nomem, nostack, preserves_flags));
    value
}
fn serial_init() {
    unsafe {
        outb(0x3f9, 0); outb(0x3fb, 0x80);
        outb(0x3f8, 1); outb(0x3f9, 0);
        outb(0x3fb, 3); outb(0x3fa, 0xc7); outb(0x3fc, 0x03);
    }
}
fn serial(message: &str) {
    for byte in message.bytes() {
        for _ in 0..100_000 {
            if unsafe { inb(0x3fd) } & 0x20 != 0 {
                unsafe { outb(0x3f8, byte); }
                break;
            }
        }
    }
}
struct LegacyPci;
impl optycore_native::pci::ConfigRead for LegacyPci {
    fn read(&mut self,bus:u8,slot:u8,function:u8,offset:u8)->u32 {
        let address=0x80000000u32 | (u32::from(bus)<<16) | (u32::from(slot)<<11)
            | (u32::from(function)<<8) | (u32::from(offset)&0xfc);
        let value:u32;
        unsafe {
            asm!("out dx, eax", in("dx") 0xcf8u16, in("eax") address, options(nomem,nostack,preserves_flags));
            asm!("in eax, dx", in("dx") 0xcfcu16, out("eax") value, options(nomem,nostack,preserves_flags));
        }
        value
    }
}
#[cfg(all(feature="real-model",not(feature="appliance-model")))]
fn real_model() -> bool {
    use optycore_native::transformer::{Model,State,generate};
    static mut STATE:State=State::new();
    let weights=include_bytes!("../build/model/stories260K.bin");
    let tokenizer=include_bytes!("../build/model/tok512.bin");
    let Some(model)=Model::load(weights) else {return false;};
    let mut out=[0u8;512];
    let state=unsafe {&mut *ptr::addr_of_mut!(STATE)};
    let Some(n)=generate(&model,state,tokenizer,&mut out,20) else {return false;};
    let Ok(result)=core::str::from_utf8(&out[..n]) else {return false;};
    serial("NATIVE_MODEL_TEXT: ");serial(result);serial("\r\n");
    if !result.starts_with("Once upon a time"){return false;}
    for (label,weights) in [("Q4_0", &include_bytes!("../build/model/q4_0.gguf")[..]),("Q8_0", &include_bytes!("../build/model/q8_0.gguf")[..])]{
        let Some(model)=Model::load_gguf(weights) else {return false;};
        state.reset();
        let Some(n)=generate(&model,state,tokenizer,&mut out,20) else {return false;};
        let Ok(result)=core::str::from_utf8(&out[..n]) else {return false;};
        serial("NATIVE_GGUF_");serial(label);serial("_TEXT: ");serial(result);serial("\r\n");
        if !result.starts_with("Once upon a time"){return false;}
        serial("NATIVE_GGUF_");serial(label);serial("_OK\r\n");
    }
    true
}
#[cfg(feature="appliance-model")]
fn real_model()->bool{
    use optycore_native::transformer::{Model,State,generate,KV_CACHE_BYTES};
    static mut STATE:State=State::new();
    let weights=include_bytes!("../build/model/q4_0.gguf");
    let tokenizer=include_bytes!("../build/model/tok512.bin");
    let Some(model)=Model::load_gguf(weights)else{return false;};
    let mut output=[0u8;512];let state=unsafe{&mut *ptr::addr_of_mut!(STATE)};
    let Some(n)=generate(&model,state,tokenizer,&mut output,20)else{return false;};
    let Ok(text)=core::str::from_utf8(&output[..n])else{return false;};
    serial("NATIVE_PRELOADED_MODEL_TEXT: ");serial(text);serial("\r\n");
    if text.starts_with("Once upon a time")&&KV_CACHE_BYTES==20480{
        serial("NATIVE_APPLIANCE_MODEL_OK\r\n");return true;
    }false
}
fn halt() -> ! {
    #[cfg(feature="vm-test")]
    unsafe{asm!("out dx, eax",in("dx") 0xf4u16,in("eax") 0x10u32,options(nomem,nostack,preserves_flags));}
    loop { unsafe { asm!("cli", "hlt", options(nomem, nostack)); } }
}
#[panic_handler]
fn panic(_: &PanicInfo) -> ! { serial("NATIVE_PANIC\r\n"); halt() }

#[no_mangle]
pub extern "efiapi" fn efi_main(image: usize, table: *const SystemTable) -> Status {
    serial_init();
    serial("OPTYCORE_UEFI_ENTRY\r\n");
    if table.is_null() { return INVALID_PARAMETER; }
    let rsdp=acpi_pointer(table);
    let boot = unsafe { (*table).boot };
    if boot.is_null() { return INVALID_PARAMETER; }
    let bars=firmware_pci::snapshot(boot);
    let get_map = unsafe { (*boot).get_memory_map };
    let exit = unsafe { (*boot).exit_boot_services };
    let buffer = unsafe { ptr::addr_of_mut!(MAP.0).cast::<u8>() };
    for _ in 0..4 {
        let mut size = MAP_CAPACITY;
        let (mut key, mut stride, mut version) = (0usize, 0usize, 0u32);
        let status = unsafe { get_map(&mut size, buffer, &mut key, &mut stride, &mut version) };
        if status != SUCCESS || size > MAP_CAPACITY {
            serial("NATIVE_MAP_FAILED\r\n"); halt();
        }
        // No firmware calls between obtaining the map key and exiting services.
        let status = unsafe { exit(image, key) };
        if status == INVALID_PARAMETER { continue; }
        if status != SUCCESS { serial("NATIVE_EXIT_FAILED\r\n"); halt(); }
        // Still on firmware-provided page tables and stack; never reclaim loader memory.
        unsafe { asm!("cli", options(nomem, nostack)); }
        serial("OPTYCORE_NATIVE_BOOT_OK\r\n");
        let map = unsafe { slice::from_raw_parts(buffer, size) };
        if conventional_pages(map, stride).unwrap_or(0) == 0 {
            serial("NATIVE_MEMORY_FAILED\r\n"); halt();
        }
        serial("NATIVE_MEMORY_MAP_OK\r\n");
        let Some(mut frames)=optycore_native::memory::Frames::new(map,stride) else {
            serial("NATIVE_FRAMES_FAILED\r\n");halt();
        };
        let (Some(first),Some(second))=(frames.reserve(4),frames.reserve(4)) else {halt();};
        if first==second || first<0x100000 || second<0x100000 {halt();}
        serial("NATIVE_FRAME_RESERVATION_OK\r\n");
        if memory_policy_smoke(first){serial("NATIVE_VRAM_DMA_POLICY_OK\r\n");}
        let (iommu_count,intel)=rsdp.and_then(|p|discover_iommu(map,stride,p)).unwrap_or((0,None));
        if iommu_count>0{serial("NATIVE_IOMMU_DISCOVERY_OK\r\n");}
        if bars.iter().flatten().next().is_some(){serial("NATIVE_FIRMWARE_BAR_RESOURCE_OK\r\n");}
        #[cfg(feature="vm-test")]
        if intel.map(|base|vm_dma::run(base,&bars)).unwrap_or(false){serial("NATIVE_VM_DMA_ROUNDTRIP_OK\r\n");}
        #[cfg(feature="vm-test")]
        if vm_paging::run(){serial("NATIVE_VM_CPU_PAGING_OK\r\n");}
        #[cfg(not(feature="vm-test"))]
        let _=intel;
        let mut count=0usize;
        let mut gpu_devices=[None;16];let mut gpu_count=0usize;
        optycore_native::pci::enumerate(&mut LegacyPci,|device| {
            if device.accelerator().is_some() && gpu_count<gpu_devices.len(){gpu_devices[gpu_count]=Some(device);gpu_count+=1;}
            count+=1;
            use optycore_native::pci::Accelerator::*;
            match device.accelerator() {
                Some(Amd)=>serial("NATIVE_AMD_DISCOVERED\r\n"),
                Some(Nvidia)=>serial("NATIVE_NVIDIA_DISCOVERED\r\n"),
                Some(OtherDisplay)=>serial("NATIVE_OTHER_DISPLAY_DISCOVERED\r\n"),
                None=>{}
            }
        });
        if count==0 {serial("NATIVE_PCI_FAILED\r\n");halt();}
        serial("NATIVE_PCI_ENUM_OK\r\n");
        let mut probes=0usize;
        for device in gpu_devices.into_iter().flatten(){
            if optycore_native::pci::resources(&mut LegacyPci,device).is_some(){probes+=1;}
        }
        if probes>0 {serial("NATIVE_GPU_RESOURCE_PROBE_OK\r\n");}
        let model = [[0, 10, 0], [0, 0, 10], [0, 0, 10]];
        let mut tokens = [0usize; 4];
        if dot_i8(&[-3, 4], &[2, 5]) == Some(14)
            && generation_budget(8, 2, 2, 10) == Some(4)
            && generate_transitions(&model, 0, 2, &mut tokens) == Some(2)
            && tokens[..2] == [1, 2] {
            serial("NATIVE_TOKEN_SMOKE_OK\r\n");
        } else { serial("NATIVE_TOKEN_SMOKE_FAILED\r\n"); }
        #[cfg(feature="real-model")]
        if real_model() {serial("NATIVE_REAL_MODEL_OK\r\n");}
        else {serial("NATIVE_REAL_MODEL_FAILED\r\n");}
        halt();
    }
    serial("NATIVE_EXIT_RETRY_EXHAUSTED\r\n"); halt()
}
