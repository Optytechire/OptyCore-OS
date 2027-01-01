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
