//! Physical-format 4 KiB IOMMU tables. No device activation in this module.
//! Intel VT-d legacy 39-bit second-level tables and AMD three-level I/O tables.
use crate::accelerator_memory::{Mapping,Permission,Requester};
const MASK:u64=0x000f_ffff_ffff_f000;
const PAGE:u64=4096;
#[repr(C,align(4096))]
#[derive(Clone,Copy)]
pub struct Page(pub [u64;512]);
impl Page{pub const ZERO:Self=Self([0;512]);}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Format{Intel,Amd}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum TableError{Range,Capacity,Duplicate,Requester,Permission}
pub struct Tables<'a>{
    pages:&'a mut[Page],base:u64,used:usize,format:Format,root:usize,context:Option<usize>,sl:usize,
}
fn address_valid(addr:u64)->bool{addr!=0&&addr&MASK==addr}
fn perm_flags(format:Format,p:Permission)->u64{
    let (r,w)=match p{Permission::DeviceRead=>(true,false),Permission::DeviceWrite=>(false,true),Permission::ReadWrite=>(true,true)};
    match format{Format::Intel=>u64::from(r)|(u64::from(w)<<1),Format::Amd=>1|(u64::from(r)<<61)|(u64::from(w)<<62)}
}
impl<'a> Tables<'a>{
    /// Caller supplies a contiguous physically backed, page-aligned arena.
    /// On any build error the entire image must be discarded, never installed.
    pub fn build(pages:&'a mut[Page],base:u64,format:Format,requester:Requester,domain:u16,maps:&[Mapping])->Result<Self,TableError>{
        if requester.segment!=0||requester.slot>=32||requester.function>=8||domain==0{return Err(TableError::Requester);}
        if !address_valid(base)||pages.is_empty()||pages.len()>1024||
            !address_valid(base.checked_add((pages.len()-1)as u64*PAGE).ok_or(TableError::Range)?){return Err(TableError::Range);}
        for p in pages.iter_mut(){*p=Page::ZERO;}
        let mut t=Self{pages,base,used:0,format,root:0,context:None,sl:0};
        if format==Format::Intel{
            t.root=t.alloc()?;let ctx=t.alloc()?;t.context=Some(ctx);t.sl=t.alloc()?;
            t.pages[t.root].0[requester.bus as usize*2]=t.addr(ctx)|1;
            let index=(requester.slot as usize*8+requester.function as usize)*2;
            t.pages[ctx].0[index]=t.addr(t.sl)|1;
            // AW 1 = 39 bits, TT 0 = second level translation, DID 1..65535.
            t.pages[ctx].0[index+1]=(u64::from(domain)<<8)|1;
        }else{t.sl=t.alloc()?;t.root=t.sl;}
        for m in maps{
            if m.len==0||m.len%PAGE!=0||m.iova%PAGE!=0||m.physical%PAGE!=0||
                m.iova<PAGE||!address_valid(m.physical)||
                m.iova.checked_add(m.len).filter(|&v|v<=1<<39).is_none()||
                m.physical.checked_add(m.len-PAGE).filter(|&v|address_valid(v)).is_none(){return Err(TableError::Range);}
            // Prevent maliciously huge map requests even before capacity runs out.
            if m.len/PAGE>t.pages.len() as u64*512{return Err(TableError::Capacity);}
            for offset in (0..m.len).step_by(PAGE as usize){
                t.map_page(m.iova+offset,m.physical+offset,m.permission)?;
            }
        }
        Ok(t)
    }
    fn alloc(&mut self)->Result<usize,TableError>{if self.used==self.pages.len(){return Err(TableError::Capacity);}let i=self.used;self.used+=1;Ok(i)}
    fn addr(&self,i:usize)->u64{self.base+i as u64*PAGE}
    fn index(&self,addr:u64)->Result<usize,TableError>{
        let i=addr.checked_sub(self.base).ok_or(TableError::Range)?;
        if i%PAGE!=0||i/PAGE>=self.used as u64{return Err(TableError::Range);}Ok((i/PAGE)as usize)
    }
    fn present(&self,e:u64)->bool{match self.format{Format::Intel=>e&3!=0,Format::Amd=>e&1!=0}}
    fn map_page(&mut self,iova:u64,phys:u64,permission:Permission)->Result<(),TableError>{
        let mut page=self.sl;
        for (shift,next_level) in [(30,2u64),(21,1u64)]{
            let i=((iova>>shift)&511)as usize;let e=self.pages[page].0[i];
            page=if self.present(e){self.index(e&MASK)?}else{
                let child=self.alloc()?;
                let flags=perm_flags(self.format,Permission::ReadWrite)|if self.format==Format::Amd{next_level<<9}else{0};
                self.pages[page].0[i]=self.addr(child)|flags;child
            };
        }
        let i=((iova>>12)&511)as usize;if self.present(self.pages[page].0[i]){return Err(TableError::Duplicate);}
        self.pages[page].0[i]=phys|perm_flags(self.format,permission);Ok(())
    }
    pub fn root_address(&self)->u64{self.addr(self.root)}
    pub fn second_level_address(&self)->u64{self.addr(self.sl)}
    pub fn used_pages(&self)->usize{self.used}
    /// Device-table entry image only; no device table MMIO programming.
    pub fn amd_dte(&self,domain:u16)->Result<[u64;4],TableError>{
        if self.format!=Format::Amd||domain==0{return Err(TableError::Requester);}
        Ok([self.addr(self.sl)|3|(3<<9)|(1<<61)|(1<<62),u64::from(domain),0,0])
    }
    /// Independent software walk of the encoded tables, including leaf and
    /// directory permissions. Useful for testing the image before activation.
    pub fn translate(&self,iova:u64,write:bool)->Option<u64>{
        if iova>=1<<39{return None;}let mut page=self.sl;
        for shift in [30,21,12]{
            let e=self.pages[page].0[((iova>>shift)&511)as usize];if !self.present(e){return None;}
            let bit=match(self.format,write){(Format::Intel,false)=>1,(Format::Intel,true)=>2,(Format::Amd,false)=>1<<61,(Format::Amd,true)=>1<<62};
            if e&bit==0{return None;}
            if shift==12{return Some((e&MASK)|(iova&4095));}
            page=self.index(e&MASK).ok()?;
        }None
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    fn requester()->Requester{Requester{segment:0,bus:2,slot:3,function:1}}
    fn mapping()->Mapping{Mapping{iova:0x200000,physical:0x800000,len:8192,permission:Permission::DeviceRead}}
    #[test]fn intel_root_context_walk(){
        let mut p=[Page::ZERO;8];let t=Tables::build(&mut p,0x100000,Format::Intel,requester(),7,&[mapping()]).unwrap();
        assert_eq!(t.root_address(),0x100000);assert_eq!(t.used_pages(),5);
        assert_eq!(t.pages[0].0[4],0x101001);assert_eq!(t.pages[1].0[50],0x102001);assert_eq!(t.pages[1].0[51],0x701);
        assert_eq!(t.translate(0x201012,false),Some(0x801012));assert_eq!(t.translate(0x201012,true),None);assert_eq!(t.translate(0x202000,false),None);
    }
    #[test]fn amd_next_levels_and_dte(){
        let mut p=[Page::ZERO;8];let t=Tables::build(&mut p,0x100000,Format::Amd,requester(),7,&[mapping()]).unwrap();
        assert_eq!(t.pages[0].0[0]>>9&7,2);assert_eq!(t.pages[1].0[1]>>9&7,1);
        assert_eq!(t.translate(0x200001,false),Some(0x800001));assert_eq!(t.translate(0x200001,true),None);
        let d=t.amd_dte(7).unwrap();assert_eq!(d[0]>>9&7,3);assert_eq!(d[1],7);
    }
    #[test]fn duplicate_and_overflow(){
        let mut p=[Page::ZERO;8];let m=mapping();
        assert!(matches!(Tables::build(&mut p,0x100000,Format::Intel,requester(),7,&[m,m]),Err(TableError::Duplicate)));
        assert!(matches!(Tables::build(&mut p,0x100000,Format::Amd,requester(),7,&[Mapping{iova:(1<<39)-4096,..m}]),Err(TableError::Range)));
    }
}
