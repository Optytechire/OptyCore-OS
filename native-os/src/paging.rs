//! x86-64 four-level supervisor paging images. No hardware writes here.
//! The VM fixture switches CR3 only briefly, using a separate identity map.
use crate::dma_tables::Page;
const PA:u64=0x000f_ffff_ffff_f000;
const P:u64=1;const W:u64=2;const PS:u64=1<<7;const NX:u64=1<<63;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Access{pub writable:bool,pub executable:bool}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Error{Address,Capacity,Conflict}
pub struct Paging<'a>{pages:&'a mut[Page],base:u64,used:usize}
impl<'a>Paging<'a>{
    pub fn new(pages:&'a mut[Page],base:u64)->Result<Self,Error>{
        if pages.is_empty()||pages.len()>1024||base==0||base&PA!=base||
            base.checked_add((pages.len()-1)as u64*4096).filter(|x|x&PA==*x).is_none(){return Err(Error::Address);}
        for p in pages.iter_mut(){*p=Page::ZERO;}
        Ok(Self{pages,base,used:1})
    }
    pub fn root(&self)->u64{self.base}
    fn addr(&self,i:usize)->u64{self.base+i as u64*4096}
    fn child(&mut self,table:usize,index:usize)->Result<usize,Error>{
        let e=self.pages[table].0[index];
        if e&P!=0 {
            if e&PS!=0{return Err(Error::Conflict);}
            let off=(e&PA).checked_sub(self.base).ok_or(Error::Address)?;
            let child=(off/4096)as usize;if child>=self.used{return Err(Error::Address);}return Ok(child);
        }
        if self.used==self.pages.len(){return Err(Error::Capacity);}
        let child=self.used;self.used+=1;
        self.pages[table].0[index]=self.addr(child)|P|W;Ok(child)
    }
    /// Lower canonical half only. 4K or 2M, no user-accessible mappings.
    pub fn map(&mut self,va:u64,pa:u64,size:u64,access:Access)->Result<(),Error>{
        if (size!=4096&&size!=2*1024*1024)||va%size!=0||pa%size!=0||
           va.checked_add(size).filter(|&x|x<=1<<47).is_none()||
           pa.checked_add(size-4096).filter(|&x|x&PA==x).is_none(){return Err(Error::Address);}
        let p3=self.child(0,((va>>39)&511)as usize)?;
        let p2=self.child(p3,((va>>30)&511)as usize)?;
        let (table,index)=if size==4096{let p1=self.child(p2,((va>>21)&511)as usize)?;(p1,((va>>12)&511)as usize)}
            else{(p2,((va>>21)&511)as usize)};
        if self.pages[table].0[index]&P!=0{return Err(Error::Conflict);}
        let flags=P|(if access.writable{W}else{0})|(if access.executable{0}else{NX})|(if size!=4096{PS}else{0});
        self.pages[table].0[index]=pa|flags;Ok(())
    }
    pub fn translate(&self,va:u64,write:bool,execute:bool)->Option<u64>{
        if va>=1<<47{return None;}let mut table=0;
        for shift in [39,30,21,12]{
            let e=self.pages[table].0[((va>>shift)&511)as usize];
            if e&P==0||(write&&e&W==0)||(execute&&e&NX!=0){return None;}
            if shift==12||(shift==21&&e&PS!=0){return Some((e&PA)|(va&((1u64<<shift)-1)));}
            let off=(e&PA).checked_sub(self.base)?;table=(off/4096)as usize;if table>=self.used{return None;}
        }None
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn map_permissions_and_huge_overlap(){
        let mut pages=[Page::ZERO;8];let mut p=Paging::new(&mut pages,0x100000).unwrap();
        p.map(0x400000,0x800000,4096,Access{writable:false,executable:false}).unwrap();
        assert_eq!(p.translate(0x400123,false,false),Some(0x800123));
        assert_eq!(p.translate(0x400123,true,false),None);assert_eq!(p.translate(0x400123,false,true),None);
        assert_eq!(p.map(0x400000,0x800000,2*1024*1024,Access{writable:true,executable:true}),Err(Error::Conflict));
    }
    #[test]fn huge_page_and_unmapped(){
        let mut pages=[Page::ZERO;4];let mut p=Paging::new(&mut pages,0x100000).unwrap();
        p.map(0x200000,0x400000,2*1024*1024,Access{writable:true,executable:true}).unwrap();
        assert_eq!(p.translate(0x3fffff,true,true),Some(0x5fffff));assert_eq!(p.translate(0x400000,false,false),None);
        assert_eq!(p.map(0x201000,0x500000,4096,Access{writable:true,executable:true}),Err(Error::Conflict));
    }
}
