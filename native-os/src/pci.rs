//! PCI configuration mechanism #1, read-only discovery.
//! Backend registration is deliberately separate from device initialization.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Accelerator { Amd, Nvidia, OtherDisplay }
#[derive(Clone, Copy, Debug)]
pub struct Device { pub bus:u8,pub slot:u8,pub function:u8,pub vendor:u16,pub device:u16,pub class:u8 }
impl Device {
    pub fn accelerator(self)->Option<Accelerator> {
        if self.class != 0x03 && self.class != 0x12 { return None; }
        Some(match self.vendor { 0x1002=>Accelerator::Amd,0x10de=>Accelerator::Nvidia,_=>Accelerator::OtherDisplay })
    }
}
pub trait ConfigRead { fn read(&mut self,bus:u8,slot:u8,function:u8,offset:u8)->u32; }
pub fn enumerate(config:&mut impl ConfigRead, mut visit:impl FnMut(Device)) {
    for bus in 0..=255u8 {
        for slot in 0..32u8 {
            let first=config.read(bus,slot,0,0);
            if first as u16 == 0xffff { continue; }
            let header=config.read(bus,slot,0,0x0c);
            let count=if header & (1<<23) != 0 {8} else {1};
            for function in 0..count {
                let id=if function==0 {first} else {config.read(bus,slot,function,0)};
                if id as u16 == 0xffff {continue;}
                let class=(config.read(bus,slot,function,8)>>24) as u8;
                visit(Device{bus,slot,function,vendor:id as u16,device:(id>>16) as u16,class});
            }
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    struct Fake;
    impl ConfigRead for Fake {
        fn read(&mut self,b:u8,s:u8,f:u8,o:u8)->u32 {
            if b!=0 || s>1 || f!=0 {return 0xffff_ffff;}
            match o {0=>if s==0 {0x1234_1002} else {0x5678_10de},8=>0x03000000, _=>0}
        }
    }
    #[test] fn dispatch_vendors() {
        let mut n=0;
        enumerate(&mut Fake,|d| {
            assert_eq!(d.accelerator(),Some(if n==0 {Accelerator::Amd} else {Accelerator::Nvidia}));
            n+=1;
        });
        assert_eq!(n,2);
    }
    #[test] fn reject_non_compute() {
        assert_eq!(Device{bus:0,slot:0,function:0,vendor:0x1002,device:1,class:4}.accelerator(),None);
    }
}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Bar {Absent, Io(u32), Memory32{base:u32,prefetch:bool},Memory64{base:u64,prefetch:bool},Unsupported}
#[derive(Clone,Copy,Debug)]
pub struct Resources{pub bars:[Bar;6],pub memory_enabled:bool,pub bus_master:bool,pub pcie:bool,pub msi:bool,pub msix:bool}
/// Inspect assigned addresses and capabilities only. No BAR sizing (which
/// requires writes), no mapping, interrupt programming, or bus-master enable.
pub fn resources(config:&mut impl ConfigRead,d:Device)->Option<Resources>{
    let mut read=|offset|config.read(d.bus,d.slot,d.function,offset);
    if (read(0x0c)>>16)&0x7f!=0{return None;}
    let command=read(0x04);let mut bars=[Bar::Absent;6];let mut i=0;
    while i<6{
        let low=read(0x10+(i as u8)*4);
        if low==0||low==u32::MAX{i+=1;continue;}
        if low&1!=0{bars[i]=Bar::Io(low&!3);}
        else{
            let prefetch=low&8!=0;
            match (low>>1)&3 {
                0=>bars[i]=Bar::Memory32{base:low&!15,prefetch},
                2 if i<5=>{let high=read(0x14+(i as u8)*4);
                    bars[i]=Bar::Memory64{base:(u64::from(high)<<32)|u64::from(low&!15),prefetch};i+=1;}
                _=>bars[i]=Bar::Unsupported,
            }
        }i+=1;
    }
    let(mut pcie,mut msi,mut msix)=(false,false,false);
    if command&(1<<20)!=0{
        let mut next=(read(0x34)&0xfc)as u8;let mut visited=0u64;
        while next!=0{
            if !(0x40..=0xfc).contains(&next)||next%4!=0{return None;}
            let bit=1u64<<(next/4);if visited&bit!=0{return None;}visited|=bit;
            let cap=read(next);match cap&255{0x05=>msi=true,0x10=>pcie=true,0x11=>msix=true,_=>{}}
            next=((cap>>8)&0xfc)as u8;
        }
    }
    Some(Resources{bars,memory_enabled:command&2!=0,bus_master:command&4!=0,pcie,msi,msix})
}
#[cfg(test)]
mod resource_tests{
    use super::*;
    struct Fake{cycle:bool}
    impl ConfigRead for Fake{
        fn read(&mut self,_:u8,_:u8,_:u8,o:u8)->u32{match o{
            0x04=>0x00100002,0x10=>0x8000000c,0x14=>1,0x18=>0x1001,0x34=>0x40,
            0x40=>if self.cycle{0x4010}else{0x4410},0x44=>0x11,_=>0}}
    }
    fn dev()->Device{Device{bus:0,slot:0,function:0,vendor:0x1002,device:1,class:3}}
    #[test]fn read_only_bar_and_caps(){let r=resources(&mut Fake{cycle:false},dev()).unwrap();
        assert_eq!(r.bars[0],Bar::Memory64{base:0x180000000,prefetch:true});assert_eq!(r.bars[2],Bar::Io(0x1000));
        assert!(r.pcie&&r.msix&&r.memory_enabled&&!r.bus_master);}
    #[test]fn cyclic_caps_rejected(){assert!(resources(&mut Fake{cycle:true},dev()).is_none());}
}
