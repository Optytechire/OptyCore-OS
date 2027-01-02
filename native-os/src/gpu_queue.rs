//! GPU-neutral command admission and software queue for AMD/NVIDIA drivers.
//! Native vendor firmware, queue descriptors, doorbells and fences are not
//! implemented. Nothing here submits commands to hardware.
use crate::{accelerator_memory::{Vram,Allocation},pci::{Device,Accelerator,Resources}};
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Vendor{Amd,Nvidia}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Error{Unsupported,Invalid,NotOwned,Full,Busy,Stale}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Binding{pub vendor:Vendor,pub bus:u8,pub slot:u8,pub function:u8,pub device:u16}
impl Binding{
    pub fn from_probe(d:Device,resources:Resources)->Result<Self,Error>{
        let vendor=match d.accelerator(){Some(Accelerator::Amd)=>Vendor::Amd,Some(Accelerator::Nvidia)=>Vendor::Nvidia,_=>return Err(Error::Unsupported)};
        if !resources.bars.iter().any(|b|matches!(b,crate::pci::Bar::Memory32{..}|crate::pci::Bar::Memory64{..})){return Err(Error::Unsupported);}
        Ok(Self{vendor,bus:d.bus,slot:d.slot,function:d.function,device:d.device})
    }
    // A PCI discovery is not firmware authorization or device readiness.
    pub const fn hardware_submission_available(&self)->bool{false}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Buffer{pub allocation:Allocation,pub offset:u64,pub len:u64}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Operation{Copy{source:Buffer,destination:Buffer},MatVec{weights:Buffer,input:Buffer,output:Buffer,rows:u32,columns:u32}}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Command{pub sequence:u64,pub owner:u32,pub operation:Operation}
pub struct Queue<const N:usize>{pub binding:Binding,items:[Option<Command>;N],head:usize,len:usize,next:u64,inflight:Option<Command>}
fn range<const M:usize>(v:&Vram<M>,owner:u32,b:Buffer)->Result<(u64,u64),Error>{
    if !v.owns(owner,b.allocation){return Err(Error::NotOwned);}
    if b.len==0||b.offset.checked_add(b.len).filter(|x|*x<=b.allocation.len).is_none(){return Err(Error::Invalid);}
    let start=b.allocation.offset.checked_add(b.offset).ok_or(Error::Invalid)?;
    Ok((start,start.checked_add(b.len).ok_or(Error::Invalid)?))
}
fn overlap(a:(u64,u64),b:(u64,u64))->bool{a.0<b.1&&b.0<a.1}
impl<const N:usize>Queue<N>{
    pub fn new(binding:Binding)->Self{Self{binding,items:[None;N],head:0,len:0,next:1,inflight:None}}
    pub fn enqueue<const M:usize>(&mut self,pool:&Vram<M>,owner:u32,op:Operation)->Result<u64,Error>{
        if N==0||self.len==N{return Err(Error::Full);}
        match op{
            Operation::Copy{source,destination}=>{
                let a=range(pool,owner,source)?;let b=range(pool,owner,destination)?;
                if source.len!=destination.len||overlap(a,b){return Err(Error::Invalid);}
            }
            Operation::MatVec{weights,input,output,rows,columns}=>{
                let a=range(pool,owner,weights)?;let b=range(pool,owner,input)?;let c=range(pool,owner,output)?;
                // INT8 reference layout: weights and activations signed i8,
                // outputs signed i32. No vendor-specific packet encoding.
                if rows==0||columns==0||weights.len!=u64::from(rows)*u64::from(columns)||
                    input.len!=u64::from(columns)||output.len!=u64::from(rows)*4||
                    overlap(a,c)||overlap(b,c){return Err(Error::Invalid);}
            }
        }
        let seq=self.next;self.next=self.next.checked_add(1).ok_or(Error::Full)?;
        self.items[(self.head+self.len)%N]=Some(Command{sequence:seq,owner,operation:op});self.len+=1;Ok(seq)
    }
    /// Revalidate ownership at dequeue (allocations may have been freed).
    /// A returned command is a software plan only. Pool pinning is future work.
    pub fn take<const M:usize>(&mut self,pool:&Vram<M>)->Result<Option<Command>,Error>{
        if self.inflight.is_some(){return Err(Error::Busy);}
        if self.len==0{return Ok(None);}
        let c=self.items[self.head].take().ok_or(Error::Stale)?;
        self.head=(self.head+1)%N;self.len-=1;
        let buffers=match c.operation{Operation::Copy{source,destination}=>[Some(source),Some(destination),None],
            Operation::MatVec{weights,input,output,..}=>[Some(weights),Some(input),Some(output)]};
        for b in buffers.into_iter().flatten(){range(pool,c.owner,b)?;}
        self.inflight=Some(c);Ok(Some(c))
    }
    pub fn complete(&mut self,sequence:u64)->Result<(),Error>{
        if self.inflight.map(|c|c.sequence)!=Some(sequence){return Err(Error::Stale);}
        self.inflight=None;Ok(())
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    use crate::pci::Bar;
    fn binding(vendor:u16)->Binding{Binding::from_probe(Device{bus:1,slot:0,function:0,vendor,device:1,class:3},
        Resources{bars:[Bar::Memory32{base:0x80000000,prefetch:true},Bar::Absent,Bar::Absent,Bar::Absent,Bar::Absent,Bar::Absent],
        memory_enabled:true,bus_master:false,pcie:true,msi:false,msix:false}).unwrap()}
    fn buf(a:Allocation)->Buffer{Buffer{allocation:a,offset:0,len:32}}
    #[test]fn both_vendors_and_stale_fence(){
        for vendor in [0x1002,0x10de]{
            let mut v=Vram::<8>::new(32768,0).unwrap();let a=v.reserve(1,4096,4096).unwrap();let b=v.reserve(1,4096,4096).unwrap();
            let mut q=Queue::<2>::new(binding(vendor));assert!(!q.binding.hardware_submission_available());
            let seq=q.enqueue(&v,1,Operation::Copy{source:buf(a),destination:buf(b)}).unwrap();
            assert_eq!(q.take(&v).unwrap().unwrap().sequence,seq);assert_eq!(q.take(&v),Err(Error::Busy));
            assert_eq!(q.complete(seq+1),Err(Error::Stale));q.complete(seq).unwrap();assert_eq!(q.take(&v),Ok(None));
        }
    }
    #[test]fn stale_allocation_and_cross_owner(){
        let mut v=Vram::<8>::new(32768,0).unwrap();let a=v.reserve(1,4096,4096).unwrap();let b=v.reserve(2,4096,4096).unwrap();
        let mut q=Queue::<2>::new(binding(0x1002));
        assert_eq!(q.enqueue(&v,1,Operation::Copy{source:buf(a),destination:buf(b)}),Err(Error::NotOwned));
        let c=v.reserve(1,4096,4096).unwrap();q.enqueue(&v,1,Operation::Copy{source:buf(a),destination:buf(c)}).unwrap();
        v.release(1,c).unwrap();assert_eq!(q.take(&v),Err(Error::NotOwned));
    }
}
