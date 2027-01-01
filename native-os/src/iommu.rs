//! ACPI discovery for IOMMU register units, not register programming.
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Vendor{Intel,Amd}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Unit{pub vendor:Vendor,pub segment:u16,pub register_base:u64}
fn sum(b:&[u8])->u8{b.iter().fold(0u8,|s,&v|s.wrapping_add(v))}
fn u16_at(b:&[u8],i:usize)->Option<u16>{Some(u16::from_le_bytes(b.get(i..i+2)?.try_into().ok()?))}
fn u32_at(b:&[u8],i:usize)->Option<u32>{Some(u32::from_le_bytes(b.get(i..i+4)?.try_into().ok()?))}
fn u64_at(b:&[u8],i:usize)->Option<u64>{Some(u64::from_le_bytes(b.get(i..i+8)?.try_into().ok()?))}
pub fn xsdt_address(rsdp:&[u8])->Option<u64>{
    if rsdp.get(..8)?!=b"RSD PTR "||sum(rsdp.get(..20)?)!=0||*rsdp.get(15)?<2{return None;}
    let n=u32_at(rsdp,20)? as usize;if n<36||sum(rsdp.get(..n)?)!=0{return None;}
    let addr=u64_at(rsdp,24)?;if addr==0{return None;}Some(addr)
}
pub fn sdt_len(h:&[u8])->Option<usize>{let n=u32_at(h,4)? as usize;if !(36..=1024*1024).contains(&n){return None;}Some(n)}
fn valid<'a>(table:&'a[u8],sig:&[u8;4])->Option<&'a[u8]>{
    if table.get(..4)?!=sig{return None;}let n=sdt_len(table)?;let t=table.get(..n)?;if sum(t)!=0{return None;}Some(t)
}
pub fn xsdt_entries(table:&[u8])->Option<impl Iterator<Item=u64>+'_>{
    let t=valid(table,b"XSDT")?;let p=&t[36..];if p.len()%8!=0{return None;}
    Some(p.chunks_exact(8).map(|d|u64::from_le_bytes(d.try_into().unwrap())))
}
pub fn units(table:&[u8],mut visit:impl FnMut(Unit))->Option<usize>{
    let vendor=match table.get(..4)?{b"DMAR"=>Vendor::Intel,b"IVRS"=>Vendor::Amd,_=>return None};
    let t=valid(table,if vendor==Vendor::Intel{b"DMAR"}else{b"IVRS"})?;
    if t.len()<48{return None;}let mut at=48;let mut count=0;
    while at<t.len(){
        let typ=if vendor==Vendor::Intel{u16_at(t,at)?}else{u16::from(*t.get(at)?)};
        let len=u16_at(t,at+2)? as usize;if len<4{return None;}
        let entry=t.get(at..at.checked_add(len)?)?;
        let unit=match(vendor,typ){
            (Vendor::Intel,0)=>{if len<16{return None;}Some(Unit{vendor,segment:u16_at(entry,6)?,register_base:u64_at(entry,8)?})}
            (Vendor::Amd,0x10|0x11|0x40)=>{if len<24{return None;}Some(Unit{vendor,segment:u16_at(entry,16)?,register_base:u64_at(entry,8)?})}
            _=>None};
        if let Some(u)=unit{if u.register_base==0||u.register_base%4096!=0{return None;}visit(u);count+=1;}
        at+=len;
    }Some(count)
}
#[cfg(test)]
mod tests{
    use super::*;
    fn seal(t:&mut[u8],sig:&[u8;4]){let n=t.len()as u32;t[..4].copy_from_slice(sig);t[4..8].copy_from_slice(&n.to_le_bytes());t[9]=0;t[9]=0u8.wrapping_sub(sum(t));}
    #[test]fn intel_and_corruption(){let mut t=[0;64];t[50..52].copy_from_slice(&16u16.to_le_bytes());t[56..64].copy_from_slice(&0xfed90000u64.to_le_bytes());seal(&mut t,b"DMAR");
        assert_eq!(units(&t,|u|assert_eq!(u.register_base,0xfed90000)),Some(1));t[56]^=1;assert_eq!(units(&t,|_|{}),None);}
    #[test]fn amd_ivhd(){let mut t=[0;72];t[48]=0x10;t[50..52].copy_from_slice(&24u16.to_le_bytes());t[56..64].copy_from_slice(&0xfed80000u64.to_le_bytes());seal(&mut t,b"IVRS");
        assert_eq!(units(&t,|u|assert_eq!(u.vendor,Vendor::Amd)),Some(1));}
    #[test]fn reject_zero_size(){let mut t=[0;52];seal(&mut t,b"DMAR");assert_eq!(units(&t,|_|{}),None);}
}
