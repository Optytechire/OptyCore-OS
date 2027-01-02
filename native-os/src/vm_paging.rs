//! VM-only, short CR3 switch. Never compiled into the standalone EFI.
use core::{arch::asm,ptr};
use optycore_native::{dma_tables::Page,paging::{Paging,Access}};
static mut TABLES:[Page;4]=[Page::ZERO;4];
static mut SENTINEL:u64=0x123456789abcdef0;
pub fn run()->bool{
    let (cr3,cr4,rsp):(u64,u64,u64);
    unsafe{asm!("mov {}, cr3",out(reg)cr3,options(nostack,preserves_flags));
        asm!("mov {}, cr4",out(reg)cr4,options(nostack,preserves_flags));
        asm!("mov {}, rsp",out(reg)rsp,options(nostack,preserves_flags));}
    // CI QEMU q35 256MiB; reject five-level paging or out-of-range code/data.
    const LIMIT:u64=256*1024*1024;
    let base=ptr::addr_of_mut!(TABLES)as u64;
    let data=ptr::addr_of_mut!(SENTINEL)as u64;
    if cr4&(1<<12)!=0||cr4&(1<<17)!=0||[base+16384,data,rsp,run as *const()as u64].iter().any(|&a|a>=LIMIT){return false;}
    let pages=unsafe{&mut *ptr::addr_of_mut!(TABLES)};
    let Ok(mut paging)=Paging::new(pages,base)else{return false;};
    for start in (0..LIMIT).step_by(2*1024*1024){
        if paging.map(start,start,2*1024*1024,Access{writable:true,executable:true}).is_err(){return false;}
    }
    if paging.translate(data,true,false)!=Some(data){return false;}
    let observed:u64;
    let root=paging.root();
    // Only the two known identity-mapped memory accesses happen under
    // the new map; the firmware map is restored before Rust resumes.
    unsafe{asm!("mov cr3, {root}","mov {observed}, [{data}]",
        "mov qword ptr [{data}], 42","mov cr3, {old}",
        root=in(reg)root,old=in(reg)cr3,data=in(reg)data,observed=out(reg)observed,
        options(nostack,preserves_flags));}
    observed==0x123456789abcdef0&&unsafe{ptr::read_volatile(ptr::addr_of!(SENTINEL))}==42
}
