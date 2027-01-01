//! Read assigned BAR lengths before ExitBootServices. No BAR writes.
use core::{ffi::c_void,ptr,slice,mem::transmute};
use optycore_native::{accelerator_memory::Requester,vram_aperture::BarResource};
use super::{BootServices,LegacyPci};
use optycore_native::pci::ConfigRead;
const PCI_IO_GUID:[u8;16]=[0x00,0xb2,0xf5,0x4c,0xb8,0x68,0xa5,0x4c,0x9e,0xec,0xb2,0x3e,0x3f,0x50,0x02,0x9a];
type Status=usize;
type Free=unsafe extern "efiapi" fn(*mut c_void)->Status;
type Locate=unsafe extern "efiapi" fn(u32,*const u8,*mut c_void,*mut usize,*mut *mut usize)->Status;
type Handle=unsafe extern "efiapi" fn(usize,*const u8,*mut *mut usize)->Status;
type Location=unsafe extern "efiapi" fn(*mut usize,*mut usize,*mut usize,*mut usize,*mut usize)->Status;
type GetBar=unsafe extern "efiapi" fn(*mut usize,u8,*mut u64,*mut *mut u8)->Status;
pub fn snapshot(boot:*const BootServices)->[Option<BarResource>;32]{
    let mut out=[None;32];let mut used=0;
    let services=unsafe{(boot as *const u8).add(24).cast::<usize>()};
    let (free,locate,handle):(Free,Locate,Handle)=unsafe{(
        transmute(*services.add(6)),transmute(*services.add(36)),transmute(*services.add(16)))};
    let(mut count,mut handles)=(0usize,ptr::null_mut());
    if unsafe{locate(2,PCI_IO_GUID.as_ptr(),ptr::null_mut(),&mut count,&mut handles)}!=0||handles.is_null(){return out;}
    if count<=1024{
        for &h in unsafe{slice::from_raw_parts(handles,count)}{
            let mut proto=ptr::null_mut();
            if unsafe{handle(h,PCI_IO_GUID.as_ptr(),&mut proto)}!=0||proto.is_null(){continue;}
            let(get_location,get_bar):(Location,GetBar)=unsafe{(transmute(*proto.add(14)),transmute(*proto.add(16)))};
            let(mut seg,mut bus,mut slot,mut function)=(0usize,0usize,0usize,0usize);
            if unsafe{get_location(proto,&mut seg,&mut bus,&mut slot,&mut function)}!=0||seg!=0||bus>255||slot>31||function>7{continue;}
            let requester=Requester{segment:seg as u16,bus:bus as u8,slot:slot as u8,function:function as u8};
            let mut pci=LegacyPci;
            let id=pci.read(requester.bus,requester.slot,requester.function,0);
            let class=(pci.read(requester.bus,requester.slot,requester.function,8)>>24)as u8;
            if class!=3&&class!=0x12&&id!=0x11e8_1234{continue;}
            for bar in 0..6u8{
                let mut resources=ptr::null_mut();
                let status=unsafe{get_bar(proto,bar,ptr::null_mut(),&mut resources)};
                if status==0&&!resources.is_null(){
                    // UEFI promises a complete ACPI resource descriptor list.
                    // Inspect only the first descriptor and its declared length.
                    if unsafe{*resources}==0x8a&&unsafe{slice::from_raw_parts(resources,3)}==[0x8a,0x2b,0]{
                        let bytes=unsafe{slice::from_raw_parts(resources,46)};
                        if let Some(resource)=BarResource::from_qword(requester,bar,bytes){
                            if used<out.len(){out[used]=Some(resource);used+=1;}
                        }
                    }
                    unsafe{free(resources.cast());}
                }
            }
        }
    }
    unsafe{free(handles.cast());}
    out
}
