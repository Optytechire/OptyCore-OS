//! Bounded GGUF v3 LE reader. No allocation, no file or firmware calls.
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Kind { F32, F16, Q4_0, Q8_0 }
impl Kind {
    fn from_code(n:u32)->Option<Self>{Some(match n{0=>Self::F32,1=>Self::F16,2=>Self::Q4_0,8=>Self::Q8_0,_=>return None})}
    pub const fn block(self)->(usize,usize){match self{Self::F32=>(1,4),Self::F16=>(1,2),Self::Q4_0=>(32,18),Self::Q8_0=>(32,34)}}
}
#[derive(Clone,Copy)]
struct Cursor<'a>{bytes:&'a[u8],at:usize}
impl<'a> Cursor<'a>{
    fn take(&mut self,n:usize)->Option<&'a[u8]>{let end=self.at.checked_add(n)?;let v=self.bytes.get(self.at..end)?;self.at=end;Some(v)}
    fn u32(&mut self)->Option<u32>{Some(u32::from_le_bytes(self.take(4)?.try_into().ok()?))}
    fn u64(&mut self)->Option<u64>{Some(u64::from_le_bytes(self.take(8)?.try_into().ok()?))}
    fn count(&mut self)->Option<usize>{usize::try_from(self.u64()?).ok()}
    fn string(&mut self)->Option<&'a str>{let n=self.count()?;core::str::from_utf8(self.take(n)?).ok()}
    fn skip(&mut self,ty:u32)->Option<()>{
        match ty {0|1|7=>{self.take(1)?;}2|3=>{self.take(2)?;}4|5|6=>{self.take(4)?;}
            10|11|12=>{self.take(8)?;}8=>{self.string()?;}
            9=>{let t=self.u32()?;let n=self.count()?;if t==9||n>self.bytes.len()-self.at{return None;}
                if let Some(size)=match t{0|1|7=>Some(1usize),2|3=>Some(2),4|5|6=>Some(4),10|11|12=>Some(8),_=>None}{self.take(n.checked_mul(size)?)?;}
                else if t==8{for _ in 0..n{self.string()?;}}else{return None;}}
            _=>return None}Some(())
    }
}
#[derive(Clone,Copy)]
struct Info<'a>{name:&'a str,dims:[usize;4],rank:usize,kind:u32,offset:usize}
fn info<'a>(c:&mut Cursor<'a>)->Option<Info<'a>>{
    let name=c.string()?;let rank=usize::try_from(c.u32()?).ok()?;if !(1..=4).contains(&rank){return None;}
    let mut dims=[1;4];for d in &mut dims[..rank]{*d=c.count()?;if *d==0{return None;}}
    let kind=c.u32()?;let offset=c.count()?;Some(Info{name,dims,rank,kind,offset})
}
pub struct Gguf<'a>{bytes:&'a[u8],metadata_at:usize,metadata:usize,info_at:usize,count:usize,base:usize,alignment:usize}
impl<'a> Gguf<'a>{
    pub fn parse(bytes:&'a[u8])->Option<Self>{
        let mut c=Cursor{bytes,at:0};if c.take(4)?!=b"GGUF"||c.u32()?!=3{return None;}
        let count=c.count()?;let metadata=c.count()?;if count>65536||metadata>65536{return None;}
        let metadata_at=c.at;let mut align=32usize;let mut has_align=false;
        for _ in 0..metadata{let name=c.string()?;let t=c.u32()?;
            if name=="general.alignment"{if t!=4||has_align{return None;}align=usize::try_from(c.u32()?).ok()?;has_align=true;}
            else{c.skip(t)?;}}
        if align==0||align>4096||!align.is_power_of_two(){return None;}
        let info_at=c.at;
        for _ in 0..count{let x=info(&mut c)?;if x.offset%align!=0{return None;}}
        let base=c.at.checked_add(align-1)?&!(align-1);if base>bytes.len(){return None;}
        let file=Self{bytes,metadata_at,metadata,info_at,count,base,alignment:align};
        // Check all tensor offsets and supported extents. Unsupported quant types
        // are discoverable by name but cannot be returned as decoded tensors.
        let mut c=Cursor{bytes,at:info_at};
        for _ in 0..count{let x=info(&mut c)?;if base.checked_add(x.offset)?>bytes.len(){return None;}
            if Kind::from_code(x.kind).is_some(){file.tensor_info(x)?;}}
        Some(file)
    }
    pub fn u32_meta(&self,key:&str)->Option<u32>{
        let mut c=Cursor{bytes:self.bytes,at:self.metadata_at};let mut found=None;
        for _ in 0..self.metadata{let name=c.string()?;let t=c.u32()?;
            if name==key{if t!=4||found.is_some(){return None;}found=Some(c.u32()?);}else{c.skip(t)?;}}
        found
    }
    pub fn string_meta(&self,key:&str)->Option<&'a str>{
        let mut c=Cursor{bytes:self.bytes,at:self.metadata_at};let mut found=None;
        for _ in 0..self.metadata{let name=c.string()?;let t=c.u32()?;
            if name==key{if t!=8||found.is_some(){return None;}found=Some(c.string()?);}else{c.skip(t)?;}}
        found
    }
    fn tensor_info(&self,x:Info<'a>)->Option<Tensor<'a>>{
        let kind=Kind::from_code(x.kind)?;let (n,b)=kind.block();
        if x.dims[0]%n!=0||x.offset%self.alignment!=0{return None;}
        let elems=x.dims.iter().try_fold(1usize,|a,&v|a.checked_mul(v))?;
        let size=(elems/n).checked_mul(b)?;let start=self.base.checked_add(x.offset)?;
        Some(Tensor{kind,dims:x.dims,rank:x.rank,data:self.bytes.get(start..start.checked_add(size)?)?})
    }
    pub fn tensor(&self,name:&str)->Option<Tensor<'a>>{
        let mut c=Cursor{bytes:self.bytes,at:self.info_at};let mut found=None;
        for _ in 0..self.count{let x=info(&mut c)?;if x.name==name{if found.is_some(){return None;}found=Some(self.tensor_info(x)?);}}
        found
    }
}
#[derive(Clone,Copy)]
pub struct Tensor<'a>{pub kind:Kind,pub dims:[usize;4],pub rank:usize,pub data:&'a[u8]}
impl<'a> Tensor<'a>{
    pub fn f32_raw(data:&'a[u8],cols:usize,rows:usize)->Option<Self>{
        if cols.checked_mul(rows)?.checked_mul(4)?!=data.len(){return None;}
        Some(Self{kind:Kind::F32,dims:[cols,rows,1,1],rank:if rows==1{1}else{2},data})
    }
    pub fn value(self,i:usize)->Option<f32>{
        let (n,b)=self.kind.block();let start=(i/n).checked_mul(b)?;
        let bytes=self.data.get(start..start.checked_add(b)?)?;
        let j=i%n;
        Some(match self.kind{
            Kind::F32=>f32::from_le_bytes(bytes.try_into().ok()?),
            Kind::F16=>half(u16::from_le_bytes(bytes.try_into().ok()?)),
            Kind::Q4_0=>{let d=half(u16::from_le_bytes([bytes[0],bytes[1]]));let q=bytes[2+j%16];let q=if j<16{q&15}else{q>>4};d*((q as i8-8)as f32)}
            Kind::Q8_0=>half(u16::from_le_bytes([bytes[0],bytes[1]]))*((bytes[2+j]as i8)as f32)})
    }
    /// Quantize activation blocks once and reuse across output rows. Scalar
    /// integer accumulator, FP32 block rescaling; reference matvec retained.
    pub fn matvec_i8(self,input:&[f32],output:&mut[f32])->Option<()>{
        if !matches!(self.kind,Kind::Q4_0|Kind::Q8_0)||input.len()>256||input.len()%32!=0{
            return self.matvec(input,output);
        }
        if self.rank>2||self.dims[0]!=input.len()||self.dims[1]!=output.len(){return None;}
        let mut activations=[[0i8;32];8];let mut scales=[0f32;8];
        for (j,chunk) in input.chunks_exact(32).enumerate(){
            let mut max=0f32;for &x in chunk{if !x.is_finite(){return None;}max=max.max(x.abs());}
            let scale=max/127.;scales[j]=scale;
            if scale!=0.{for (i,&x) in chunk.iter().enumerate(){let v=x/scale;
                activations[j][i]=((v+if v>=0.{0.5}else{-0.5})as i32).clamp(-127,127)as i8;}}
        }
        let (_,b)=self.kind.block();let blocks=input.len()/32;
        for (row,dst) in output.iter_mut().enumerate(){
            let mut sum=0.;
            for j in 0..blocks{
                let at=(row*blocks+j).checked_mul(b)?;let block=self.data.get(at..at+b)?;
                let scale=half(u16::from_le_bytes([block[0],block[1]]));
                let mut part=0i32;
                for i in 0..32{
                    let q=if self.kind==Kind::Q8_0{block[2+i]as i8}else{
                        let v=block[2+i%16];(if i<16{v&15}else{v>>4})as i8-8};
                    part+=i32::from(q)*i32::from(activations[j][i]);
                }
                sum+=(part as f32)*scale*scales[j];
            }
            if !sum.is_finite(){return None;}*dst=sum;
        }Some(())
    }
    pub fn matvec(self,input:&[f32],output:&mut[f32])->Option<()>{
        if self.rank>2||self.dims[0]!=input.len()||self.dims[1]!=output.len(){return None;}
        let (n,b)=self.kind.block();let blocks=input.len()/n;
        for (row,dst) in output.iter_mut().enumerate(){
            let mut sum=0.;
            if matches!(self.kind,Kind::Q4_0|Kind::Q8_0){
                for (j,chunk) in input.chunks_exact(32).enumerate(){
                    let at=(row*blocks+j).checked_mul(b)?;
                    let block=self.data.get(at..at+b)?;
                    let scale=half(u16::from_le_bytes([block[0],block[1]]));let mut part=0.;
                    for i in 0..32{let q=if self.kind==Kind::Q8_0{block[2+i]as i8}else{let v=block[2+i%16];(if i<16{v&15}else{v>>4})as i8-8};part+=(q as f32)*chunk[i];}
                    sum+=scale*part;
                }
            }else{for (j,&x) in input.iter().enumerate(){sum+=self.value(row*input.len()+j)?*x;}}
            if !sum.is_finite(){return None;}*dst=sum;
        }Some(())
    }
}
/// Convert finite FP32 to binary16, round-to-nearest-even; reject overflow.
pub fn to_half(x:f32)->Option<u16>{
    let bits=x.to_bits();let sign=((bits>>16)&0x8000)as u16;
    let e=((bits>>23)&255)as i32;let frac=bits&0x7fffff;
    if e==255{return None;}if e==0{return Some(sign);}
    let he=e-112;
    if he>=31{return None;}
    if he<=0{
        if he< -10{return Some(sign);}
        let full=frac|0x800000;let shift=(14-he)as u32;
        let q=full>>shift;let rem=full&((1u32<<shift)-1);let mid=1u32<<(shift-1);
        return Some(sign|((q+u32::from(rem>mid||(rem==mid&&q&1!=0)))as u16));
    }
    let q=((he as u32)<<10)|(frac>>13);let rem=frac&8191;
    let rounded=q+u32::from(rem>4096||(rem==4096&&q&1!=0));
    if rounded>=0x7c00{return None;}Some(sign|rounded as u16)
}
pub fn half(h:u16)->f32{
    let sign=((h as u32)&0x8000)<<16;let exponent=(h>>10)&31;let fraction=(h&1023)as u32;
    if exponent==0{if fraction==0{return f32::from_bits(sign);}let value=(fraction as f32)*0.000000059604644775390625;return if sign!=0{-value}else{value};}
    let exp=if exponent==31{255}else{exponent as u32+112};
    f32::from_bits(sign|(exp<<23)|(fraction<<13))
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn half_values(){assert_eq!(half(0x3c00),1.);assert_eq!(half(0xc000),-2.);assert_eq!(half(1),5.9604645e-8);}
    #[test]fn q4_order(){let mut data=[0x98u8;18];data[..2].copy_from_slice(&0x3c00u16.to_le_bytes());let t=Tensor{kind:Kind::Q4_0,dims:[32,1,1,1],rank:2,data:&data};assert_eq!(t.value(0),Some(0.));assert_eq!(t.value(16),Some(1.));let mut out=[0.];t.matvec(&[1.;32],&mut out).unwrap();assert_eq!(out,[16.]);}
    #[test]fn q8_signed(){let mut data=[255;34];data[..2].copy_from_slice(&0x3800u16.to_le_bytes());let t=Tensor{kind:Kind::Q8_0,dims:[32,1,1,1],rank:2,data:&data};let mut out=[0.];t.matvec(&[1.;32],&mut out).unwrap();assert_eq!(out,[-16.]);}
    #[test]fn half_roundtrip(){for h in 0..=u16::MAX{let v=half(h);if v.is_finite(){assert_eq!(to_half(v),Some(h));}}}
    #[test]fn int8_activation_dot(){
        let mut data=[255;34];data[..2].copy_from_slice(&0x3800u16.to_le_bytes());
        let t=Tensor{kind:Kind::Q8_0,dims:[32,1,1,1],rank:2,data:&data};
        let inp=core::array::from_fn::<_,32,_>(|i|i as f32/32.0-0.5);
        let(mut a,mut b)=([0.],[0.]);t.matvec(&inp,&mut a).unwrap();t.matvec_i8(&inp,&mut b).unwrap();
        assert!((a[0]-b[0]).abs()<0.1);
    }
    #[test]fn reject_truncated(){assert!(Gguf::parse(b"GGUF").is_none());}
}
