//! Bounded VRAM address-space allocator and DMA mapping policy.
//! This is software bookkeeping: no MMIO, page-table installation or DMA enable.
pub const PAGE:u64=4096;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Allocation {pub offset:u64,pub len:u64,pub owner:u32,id:u64}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Error {Invalid,Exhausted,Conflict,NotOwned,Unsupported}
fn aligned(v:u64,a:u64)->Option<u64>{if !a.is_power_of_two(){return None;}Some(v.checked_add(a-1)?&!(a-1))}
fn overlaps(a:u64,alen:u64,b:u64,blen:u64)->bool{
    match(a.checked_add(alen),b.checked_add(blen)){(Some(ae),Some(be))=>a<be&&b<ae,_=>true}
}
pub struct Vram<const N:usize>{capacity:u64,reserved:u64,slots:[Option<Allocation>;N],next_id:u64}
impl<const N:usize> Vram<N>{
    pub fn new(capacity:u64,reserved:u64)->Result<Self,Error>{
        if capacity%PAGE!=0||reserved%PAGE!=0||reserved>capacity{return Err(Error::Invalid);}
        Ok(Self{capacity,reserved,slots:[None;N],next_id:1})
    }
    pub fn reserve(&mut self,owner:u32,bytes:u64,alignment:u64)->Result<Allocation,Error>{
        if owner==0||bytes==0||alignment<PAGE||!alignment.is_power_of_two(){return Err(Error::Invalid);}
        let len=aligned(bytes,PAGE).ok_or(Error::Invalid)?;
        let slot=self.slots.iter().position(Option::is_none).ok_or(Error::Exhausted)?;
        let mut start=aligned(self.reserved,alignment).ok_or(Error::Exhausted)?;
        loop{
            if start.checked_add(len).filter(|&x|x<=self.capacity).is_none(){return Err(Error::Exhausted);}
            if let Some(a)=self.slots.iter().flatten().find(|a|overlaps(start,len,a.offset,a.len)){
                start=aligned(a.offset.checked_add(a.len).ok_or(Error::Invalid)?,alignment).ok_or(Error::Exhausted)?;
            }else{break;}
        }
        let id=self.next_id;self.next_id=self.next_id.checked_add(1).ok_or(Error::Exhausted)?;
        let a=Allocation{offset:start,len,owner,id};self.slots[slot]=Some(a);Ok(a)
    }
    pub fn release(&mut self,owner:u32,a:Allocation)->Result<(),Error>{
        if owner!=a.owner{return Err(Error::NotOwned);}
        let entry=self.slots.iter_mut().find(|x|**x==Some(a)).ok_or(Error::NotOwned)?;
        *entry=None;Ok(())
    }
    pub fn owns(&self,owner:u32,a:Allocation)->bool{owner==a.owner&&self.slots.iter().any(|e|*e==Some(a))}
    pub fn free_bytes(&self)->u64{self.capacity-self.reserved-self.slots.iter().flatten().map(|a|a.len).sum::<u64>()}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Requester{pub segment:u16,pub bus:u8,pub slot:u8,pub function:u8}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Permission{DeviceRead,DeviceWrite,ReadWrite}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Pinned{pub owner:u32,pub physical:u64,pub len:u64}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Mapping{pub iova:u64,pub physical:u64,pub len:u64,pub permission:Permission}
pub struct DmaDomain<const N:usize>{
    requester:Requester,owner:u32,limit:u64,maps:[Option<Mapping>;N],
}
impl<const N:usize>DmaDomain<N>{
    pub fn new(requester:Requester,owner:u32,address_bits:u8)->Result<Self,Error>{
        if requester.slot>=32||requester.function>=8||owner==0||!(32..=52).contains(&address_bits){return Err(Error::Invalid);}
        Ok(Self{requester,owner,limit:1u64<<address_bits,maps:[None;N]})
    }
    /// Plan only. 'Pinned' represents a reservation from a future physical
    /// pin manager, not proof that arbitrary memory is safe to DMA into.
    pub fn plan(&mut self,pin:Pinned,iova:u64,len:u64,permission:Permission)->Result<Mapping,Error>{
        if pin.owner!=self.owner{return Err(Error::NotOwned);}
        if len==0||len>pin.len||pin.physical<PAGE||iova<PAGE||
            pin.physical%PAGE!=0||iova%PAGE!=0||len%PAGE!=0||
            pin.physical.checked_add(pin.len).is_none()||
            iova.checked_add(len).filter(|&x|x<=self.limit).is_none(){return Err(Error::Invalid);}
        if self.maps.iter().flatten().any(|m|overlaps(iova,len,m.iova,m.len)||overlaps(pin.physical,len,m.physical,m.len)){return Err(Error::Conflict);}
        let slot=self.maps.iter_mut().find(|m|m.is_none()).ok_or(Error::Exhausted)?;
        let m=Mapping{iova,physical:pin.physical,len,permission};*slot=Some(m);Ok(m)
    }
    pub fn unplan(&mut self,requester:Requester,m:Mapping)->Result<(),Error>{
        if requester!=self.requester{return Err(Error::NotOwned);}
        let e=self.maps.iter_mut().find(|e|**e==Some(m)).ok_or(Error::NotOwned)?;*e=None;Ok(())
    }
    /// A planner is never a hardware authorization.
    pub const fn hardware_dma_enabled(&self)->bool{false}
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn allocation_reuse_and_stale_handle(){
        let mut v=Vram::<4>::new(16*PAGE,PAGE).unwrap();
        let a=v.reserve(1,1,PAGE).unwrap();let b=v.reserve(2,2*PAGE,4*PAGE).unwrap();
        assert_eq!((a.offset,a.len,b.offset),(PAGE,PAGE,4*PAGE));assert_eq!(v.free_bytes(),12*PAGE);
        assert_eq!(v.release(2,a),Err(Error::NotOwned));v.release(1,a).unwrap();
        let c=v.reserve(1,PAGE,PAGE).unwrap();assert_eq!(a.offset,c.offset);
        assert_eq!(v.release(1,a),Err(Error::NotOwned));
    }
    #[test]fn exhaustion_and_alignment(){let mut v=Vram::<1>::new(2*PAGE,PAGE).unwrap();
        assert_eq!(v.reserve(1,2*PAGE,PAGE),Err(Error::Exhausted));assert_eq!(v.reserve(1,1,3*PAGE),Err(Error::Invalid));}
    #[test]fn dma_conflicts_permissions_and_ownership(){
        let r=Requester{segment:0,bus:1,slot:0,function:0};let mut d=DmaDomain::<2>::new(r,7,32).unwrap();
        let p=Pinned{owner:7,physical:0x100000,len:2*PAGE};
        let m=d.plan(p,0x200000,PAGE,Permission::DeviceRead).unwrap();
        assert_eq!(d.plan(p,0x300000,PAGE,Permission::ReadWrite),Err(Error::Conflict));
        assert_eq!(d.plan(Pinned{owner:8,..p},0x300000,PAGE,Permission::DeviceWrite),Err(Error::NotOwned));
        assert_eq!(d.plan(p,0xfffff000,2*PAGE,Permission::ReadWrite),Err(Error::Invalid));
        assert!(!d.hardware_dma_enabled());d.unplan(r,m).unwrap();assert!(d.plan(p,0x300000,PAGE,Permission::DeviceWrite).is_ok());
    }
}
