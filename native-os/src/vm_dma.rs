//! QEMU-only live remapping experiment. Never built into production appliance.
//! Uses only the explicitly emulated EDU PCI device and Intel IOMMU.
use core::{arch::asm,ptr,sync::atomic::{fence,Ordering}};
use optycore_native::{accelerator_memory::{Mapping,Permission,Requester},dma_tables::{Page,Tables,Format},pci::{ConfigRead,Device},vram_aperture::BarResource};
use super::{LegacyPci,serial};
static mut PAGES:[Page;8]=[Page::ZERO;8];
static mut INPUT:Page=Page::ZERO;
static mut OUTPUT:Page=Page::ZERO;
unsafe fn r32(base:u64,off:u64)->u32{ptr::read_volatile((base+off)as*const u32)}
unsafe fn r64(base:u64,off:u64)->u64{ptr::read_volatile((base+off)as*const u64)}
unsafe fn w32(base:u64,off:u64,v:u32){ptr::write_volatile((base+off)as*mut u32,v)}
unsafe fn w64(base:u64,off:u64,v:u64){ptr::write_volatile((base+off)as*mut u64,v)}
fn wait(mut predicate:impl FnMut()->bool)->bool{
    for _ in 0..25_000_000{if predicate(){return true;}core::hint::spin_loop();}false
}
unsafe fn pci_command(d:Device,command:u16){
    let address=0x80000004u32|(u32::from(d.bus)<<16)|(u32::from(d.slot)<<11)|(u32::from(d.function)<<8);
    asm!("out dx, eax",in("dx")0xcf8u16,in("eax")address,options(nomem,nostack,preserves_flags));
    asm!("out dx, ax",in("dx")0xcfcu16,in("ax")command,options(nomem,nostack,preserves_flags));
}
pub fn run(iommu:u64,bars:&[Option<BarResource>])->bool{
    let mut found=None;
    optycore_native::pci::enumerate(&mut LegacyPci,|d|{if d.vendor==0x1234&&d.device==0x11e8{found=Some(d);}});
    let Some(dev)=found else{return false;};
    let req=Requester{segment:0,bus:dev.bus,slot:dev.slot,function:dev.function};
    let Some(bar)=bars.iter().flatten().find(|r|r.requester==req&&r.bar==0&&r.len>=0x100000&&r.translation==0)else{return false;};
    let base=bar.bus_base;
    if !(0x80000000..0x1_0000_0000).contains(&base)||iommu!=0xfed90000{return false;}
    unsafe{
        // Fixed VM profile: no existing translation, only 39-bit legacy mode.
        if r32(iommu,0x1c)&(1<<31)!=0||r64(iommu,8)&(1<<9)==0{return false;}
        let command=LegacyPci.read(dev.bus,dev.slot,dev.function,4)as u16;
        pci_command(dev,command|2);
        if r32(base,0)&0xffff!=0x00ed{pci_command(dev,command);return false;}
        let pages=&mut *ptr::addr_of_mut!(PAGES);
        let physical=pages.as_ptr()as u64;
        let input=ptr::addr_of_mut!(INPUT)as u64;
        let output=ptr::addr_of_mut!(OUTPUT)as u64;
        if physical>=0x10000000||input>=0x10000000||output>=0x10000000{return false;}
        let maps=[
            Mapping{iova:0x100000,physical:input,len:4096,permission:Permission::DeviceRead},
            Mapping{iova:0x101000,physical:output,len:4096,permission:Permission::DeviceWrite}];
        let Ok(t)=Tables::build(pages,physical,Format::Intel,req,1,&maps)else{return false;};
        if t.translate(0x100000,false)!=Some(input)||t.translate(0x100000,true).is_some()||t.translate(0x101000,true)!=Some(output)||t.translate(0x102000,false).is_some(){return false;}
        serial("NATIVE_VTD_TABLE_IMAGE_OK\r\n");
        for i in 0..16usize{ptr::write_volatile((input as *mut u64).add(i),0x4f50545900000000|i as u64);ptr::write_volatile((output as *mut u64).add(i),0);}
        fence(Ordering::SeqCst);
        w64(iommu,0x20,t.root_address());
        w32(iommu,0x18,1<<30);
        if !wait(||r32(iommu,0x1c)&(1<<30)!=0){return false;}
        w64(iommu,0x28,(1<<63)|(1<<61));
        if !wait(||r64(iommu,0x28)&(1<<63)==0){return false;}
        let iro=((r64(iommu,0x10)>>8)&0x3ff)*16;
        if iro==0||iro+8>=4096{return false;}
        w64(iommu,iro+8,(1<<63)|(1<<60));
        if !wait(||r64(iommu,iro+8)&(1<<63)==0){return false;}
        w32(iommu,0x18,1<<31);
        if !wait(||r32(iommu,0x1c)&(1<<31)!=0){return false;}
        serial("NATIVE_VM_IOMMU_ENABLED\r\n");
        pci_command(dev,command|6);
        // DMA input IOVA into EDU's internal buffer, then back to a
        // different IOVA mapped to a write-only physical page.
        w64(base,0x80,0x100000);w64(base,0x88,0x40000);w64(base,0x90,128);w64(base,0x98,1);
        let mut ok=wait(||r64(base,0x98)&1==0);
        if ok{
            w64(base,0x80,0x40000);w64(base,0x88,0x101000);w64(base,0x90,128);w64(base,0x98,3);
            ok=wait(||r64(base,0x98)&1==0);
        }
        fence(Ordering::SeqCst);
        if ok{for i in 0..16usize{if ptr::read_volatile((output as*const u64).add(i))!=0x4f50545900000000|i as u64{ok=false;}}}
        // Negative test: EDU tries to overwrite the input mapping, which
        // is device-read-only. Sentinel must remain unchanged. Report
        // FSTS.PPF separately (emulator/device fault visibility may differ).
        if ok{
            serial("NATIVE_VM_DMA_DATA_MATCH_OK\r\n");
            ptr::write_volatile(input as *mut u64,0xdeadbeefcafebabe);
            fence(Ordering::SeqCst);
            w64(base,0x80,0x40000);w64(base,0x88,0x100000);w64(base,0x90,8);w64(base,0x98,3);
            let done=wait(||r64(base,0x98)&1==0);
            fence(Ordering::SeqCst);
            let unchanged=ptr::read_volatile(input as*const u64)==0xdeadbeefcafebabe;
            if done{serial("NATIVE_VM_NEGATIVE_DMA_COMPLETED\r\n");}
            if unchanged{serial("NATIVE_VM_PROTECTED_BUFFER_UNCHANGED\r\n");}
            if r32(iommu,0x34)&2!=0{serial("NATIVE_VM_IOMMU_FAULT_REPORTED\r\n");}
            else{serial("NATIVE_VM_IOMMU_NO_PPF\r\n");}
            // The protected bytes must remain intact after a completed
            // attempted DMA. PPF visibility is logged independently.
            ok=done&&unchanged;
            if ok{serial("NATIVE_VM_IOMMU_WRITE_DENIED_OK\r\n");}
        }
        pci_command(dev,command&!4);
        w32(iommu,0x18,0);
        let stopped=wait(||r32(iommu,0x1c)&(1<<31)==0);
        ok&&stopped
    }
}
