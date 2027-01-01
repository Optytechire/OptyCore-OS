#![no_std]
#![no_main]

use core::{arch::asm, panic::PanicInfo, ptr, slice};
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
fn halt() -> ! {
    loop { unsafe { asm!("cli", "hlt", options(nomem, nostack)); } }
}
#[panic_handler]
fn panic(_: &PanicInfo) -> ! { serial("NATIVE_PANIC\r\n"); halt() }

#[no_mangle]
pub extern "efiapi" fn efi_main(image: usize, table: *const SystemTable) -> Status {
    serial_init();
    serial("OPTYCORE_UEFI_ENTRY\r\n");
    if table.is_null() { return INVALID_PARAMETER; }
    let boot = unsafe { (*table).boot };
    if boot.is_null() { return INVALID_PARAMETER; }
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
        let model = [[0, 10, 0], [0, 0, 10], [0, 0, 10]];
        let mut tokens = [0usize; 4];
        if dot_i8(&[-3, 4], &[2, 5]) == Some(14)
            && generation_budget(8, 2, 2, 10) == Some(4)
            && generate_transitions(&model, 0, 2, &mut tokens) == Some(2)
            && tokens[..2] == [1, 2] {
            serial("NATIVE_TOKEN_SMOKE_OK\r\n");
        } else { serial("NATIVE_TOKEN_SMOKE_FAILED\r\n"); }
        halt();
    }
    serial("NATIVE_EXIT_RETRY_EXHAUSTED\r\n"); halt()
}
