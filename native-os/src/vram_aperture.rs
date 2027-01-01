//! Physical PCI BAR resource discovery and explicit VRAM aperture bindings.
//! A memory BAR is not proof of VRAM. A vendor backend must confirm that
//! it maps a linear VRAM interval, and its capacity, before binding.
use crate::accelerator_memory::{Vram,Allocation,Error,PAGE,Requester};
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct BarResource{pub requester:Requester,pub bar:u8,pub bus_base:u64,pub len:u64,pub translation:u64}
impl BarResource{
    /// UEFI GetBarAttributes QWORD descriptor, followed by End Tag.
    /// This parser is also useful for independent firmware fixture tests.
    pub fn from_qword(requester:Requester,bar:u8,desc:&[u8])->Option<Self>{
        if bar>=6||desc.get(..3)?!=[0x8a,0x2b,0]||*desc.get(3)?!=0{return None;}
        let get=|i:usize|Some(u64::from_le_bytes(desc.get(i..i+8)?.try_into().ok()?));
        let base=get(14)?;let translation=get(30)?;let len=get(38)?;
        if len==0||base==0||base.checked_add(len).is_none(){return None;}
        Some(Self{requester,bar,bus_base:base,len,translation})
    }
}
/// Authorization provided only by a vendor's memory-init implementation.
/// This is intentionally not inferred from PCI BAR size or prefetch bits.
#[derive(Clone,Copy,Debug)]
pub struct ConfirmedLinearVram{pub total:u64,pub reserved:u64,pub offset:u64,pub visible:u64}
pub struct PhysicalVram<const N:usize>{allocator:Vram<N>,bar:BarResource,layout:ConfirmedLinearVram}
impl<const N:usize>PhysicalVram<N>{
    pub fn bind(bar:BarResource,layout:ConfirmedLinearVram)->Result<Self,Error>{
        if bar.translation!=0||bar.bus_base%PAGE!=0||layout.visible==0||layout.visible%PAGE!=0||
           layout.offset%PAGE!=0||layout.visible>bar.len||
           layout.offset.checked_add(layout.visible).filter(|&x|x<=layout.total).is_none(){return Err(Error::Invalid);}
        Ok(Self{allocator:Vram::new(layout.total,layout.reserved)?,bar,layout})
    }
    pub fn reserve(&mut self,owner:u32,bytes:u64,align:u64)->Result<Allocation,Error>{self.allocator.reserve(owner,bytes,align)}
    pub fn release(&mut self,owner:u32,a:Allocation)->Result<(),Error>{self.allocator.release(owner,a)}
    /// Resolve only a currently owned, completely visible allocation. Does
    /// not install a CPU page mapping or grant DMA access to this address.
    pub fn visible_bus_address(&self,owner:u32,a:Allocation)->Result<u64,Error>{
        if !self.allocator.owns(owner,a){return Err(Error::NotOwned);}
        let end=a.offset.checked_add(a.len).ok_or(Error::Invalid)?;
        if a.offset<self.layout.offset||end>self.layout.offset+self.layout.visible{return Err(Error::Unsupported);}
        self.bar.bus_base.checked_add(a.offset-self.layout.offset).ok_or(Error::Invalid)
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    fn req()->Requester{Requester{segment:0,bus:1,slot:0,function:0}}
    #[test]fn qword_and_window(){
        let mut d=[0;46];d[..3].copy_from_slice(&[0x8a,0x2b,0]);d[14..22].copy_from_slice(&0x80000000u64.to_le_bytes());d[38..46].copy_from_slice(&(4*PAGE).to_le_bytes());
        let bar=BarResource::from_qword(req(),0,&d).unwrap();
        let mut v=PhysicalVram::<4>::bind(bar,ConfirmedLinearVram{total:16*PAGE,reserved:PAGE,offset:0,visible:4*PAGE}).unwrap();
        let a=v.reserve(1,2*PAGE,PAGE).unwrap();assert_eq!(v.visible_bus_address(1,a),Ok(0x80001000));
        let b=v.reserve(1,2*PAGE,PAGE).unwrap();assert_eq!(v.visible_bus_address(1,b),Err(Error::Unsupported));
        v.release(1,a).unwrap();assert_eq!(v.visible_bus_address(1,a),Err(Error::NotOwned));
    }
    #[test]fn reject_unproven_translation(){
        let bar=BarResource{requester:req(),bar:0,bus_base:0x80000000,len:PAGE,translation:PAGE};
        assert!(PhysicalVram::<4>::bind(bar,ConfirmedLinearVram{total:PAGE,reserved:0,offset:0,visible:PAGE}).is_err());
    }
}
