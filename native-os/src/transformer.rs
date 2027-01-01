//! Bounded, allocation-free scalar FP32 decoder for the public Stories260K
//! legacy llama2.c checkpoint. Model math follows the published Llama architecture.
//! Independent Rust implementation; reference format: karpathy/llama2.c (MIT).
use crate::gguf::{Gguf,Tensor,half,to_half};
const D:usize=64; const L:usize=5; const H:usize=8; const KV:usize=32;
const V:usize=512; const MAX_FF:usize=256; const CONTEXT:usize=32;
pub struct Model<'a> {
    bytes:&'a [u8], regions:[Option<(usize,Tensor<'a>)>;48], hidden:usize, emb:usize, att:usize, q:usize,k:usize,v:usize,
    o:usize,ff:usize,w1:usize,w2:usize,w3:usize,norm:usize,cls:usize,
}
impl<'a> Model<'a> {
    pub fn load(bytes:&'a [u8])->Option<Self> {
        let read=|i:usize| -> Option<i32> {Some(i32::from_le_bytes(bytes.get(i*4..i*4+4)?.try_into().ok()?))};
        if read(0)?!=64 || read(2)?!=5 || read(3)?!=8 || read(4)?!=4 || read(5)?.checked_abs()?!=512 || read(6)?!=512 {return None;}
        let hidden=usize::try_from(read(1)?).ok()?;
        if hidden==0 || hidden>MAX_FF {return None;}
        let mut cursor=7;
        let mut take=|n:usize| {let a=cursor;cursor+=n;a};
        let emb=take(V*D);let att=take(L*D);let q=take(L*D*D);let k=take(L*D*KV);
        let v=take(L*D*KV);let o=take(L*D*D);let ff=take(L*D);
        let w1=take(L*D*hidden);let w2=take(L*hidden*D);let w3=take(L*D*hidden);
        let norm=take(D);take(512*(D/H));
        let cls=if read(5)?>0 {emb} else {take(V*D)};
        if cursor.checked_mul(4)?!=bytes.len() {return None;}
        let model=Self{bytes,regions:[None;48],hidden,emb,att,q,k,v,o,ff,w1,w2,w3,norm,cls};
        // Reject NaNs and infinities before executing untrusted numeric data.
        if (7..cursor).any(|i| !model.w(i).is_finite()) {return None;}
        Some(model)
    }
    /// Load the Llama tensor names used by the experimental Stories260K GGUF.
    /// The fixed architecture bounds remain intentionally strict.
    pub fn load_gguf(bytes:&'a[u8])->Option<Self>{
        let file=Gguf::parse(bytes)?;
        if file.string_meta("general.architecture")?!="llama" ||
            file.u32_meta("llama.embedding_length")?!=64 ||
            file.u32_meta("llama.block_count")?!=5 ||
            file.u32_meta("llama.attention.head_count")?!=8 ||
            file.u32_meta("llama.attention.head_count_kv")?!=4 {return None;}
        let hidden=file.u32_meta("llama.feed_forward_length")? as usize;
        if hidden==0||hidden>MAX_FF{return None;}
        let mut cursor=7;
        let mut take=|n:usize|{let a=cursor;cursor+=n;a};
        let emb=take(V*D);let att=take(L*D);let q=take(L*D*D);let k=take(L*D*KV);
        let v=take(L*D*KV);let o=take(L*D*D);let ff=take(L*D);
        let w1=take(L*D*hidden);let w2=take(L*hidden*D);let w3=take(L*D*hidden);
        let norm=take(D);let cls=take(V*D);
        let mut regions=[None;48];let mut i=0;
        let mut bind=|at:usize,name:&str,cols:usize,rows:usize|->Option<()>{
            let t=file.tensor(name)?;
            if t.dims!=[cols,rows,1,1]||t.rank!=if rows==1{1}else{2}{return None;}
            regions[i]=Some((at,t));i+=1;Some(())
        };
        bind(emb,"token_embd.weight",D,V)?;
        bind(norm,"output_norm.weight",D,1)?;
        // Explicit output tensor in this test artifact (may share copied embedding weights).
        bind(cls,"output.weight",D,V)?;
        let specs=[("attn_norm.weight",att,D,1),("attn_q.weight",q,D,D),
            ("attn_k.weight",k,D,KV),("attn_v.weight",v,D,KV),("attn_output.weight",o,D,D),
            ("ffn_norm.weight",ff,D,1),("ffn_gate.weight",w1,D,hidden),
            ("ffn_down.weight",w2,hidden,D),("ffn_up.weight",w3,D,hidden)];
        for layer in 0..L{
            for &(suffix,base,cols,rows) in &specs{
                let mut name=[0u8;32];name[..6].copy_from_slice(b"blk.0.");
                name[4]=b'0'+layer as u8;name[6..6+suffix.len()].copy_from_slice(suffix.as_bytes());
                bind(base+layer*cols*rows,core::str::from_utf8(&name[..6+suffix.len()]).ok()?,cols,rows)?;
            }
        }
        Some(Self{bytes:&[],regions,hidden,emb,att,q,k,v,o,ff,w1,w2,w3,norm,cls})
    }
    #[inline] fn w(&self,i:usize)->f32 {
        if self.bytes.is_empty(){
            for &(base,t) in self.regions.iter().flatten(){
                let size=t.dims[0]*t.dims[1];
                if i>=base&&i-base<size{return t.value(i-base).unwrap_or(f32::NAN);}
            }return f32::NAN;
        }
        f32::from_le_bytes(self.bytes[i*4..i*4+4].try_into().unwrap())
    }
    fn mat(&self,offset:usize,input:&[f32],output:&mut [f32])->Option<()> {
        if self.bytes.is_empty(){
            let (_,t)=self.regions.iter().flatten().find(|(base,_)|*base==offset)?;
            return t.matvec_i8(input,output);
        }
        for (row,dst) in output.iter_mut().enumerate() {
            let mut s=0.;
            for (i,&x) in input.iter().enumerate(){s+=self.w(offset+row*input.len()+i)*x;}
            *dst=s;
        }Some(())
    }
    fn rms(&self,offset:usize,input:&[f32;D])->[f32;D] {
        let sum=input.iter().fold(0.,|s,&x|s+x*x);
        let scale=1./libm::sqrtf(sum/D as f32+1e-5);
        core::array::from_fn(|i|self.w(offset+i)*(scale*input[i]))
    }
    pub fn step(&self,state:&mut State,token:usize)->Option<usize> {
        let pos=state.position;
        if token>=V || pos>=CONTEXT {return None;}
        let mut x=core::array::from_fn(|i|self.w(self.emb+token*D+i));
        for layer in 0..L {
            let z=self.rms(self.att+layer*D,&x);
            let mut q=[0.;D];let mut k=[0.;KV];let mut v=[0.;KV];
            self.mat(self.q+layer*D*D,&z,&mut q)?;
            self.mat(self.k+layer*D*KV,&z,&mut k)?;
            self.mat(self.v+layer*D*KV,&z,&mut v)?;
            let head=D/H;
            for i in (0..D).step_by(2) {
                let angle=pos as f32/libm::powf(10000.,(i%head) as f32/head as f32);
                let c=libm::cosf(angle);let s=libm::sinf(angle);
                let rotate=|a:&mut [f32]| {let x=a[i];let y=a[i+1];a[i]=x*c-y*s;a[i+1]=x*s+y*c;};
                rotate(&mut q);if i<KV {rotate(&mut k);}
            }
            for i in 0..KV{state.keys[layer][pos][i]=to_half(k[i])?;state.values[layer][pos][i]=to_half(v[i])?;}
            let mut att=[0.;D];
            for h in 0..H {
                let qi=h*head;let ki=(h/2)*head;
                let mut scores=[0.;CONTEXT];
                let scale=libm::sqrtf(head as f32);
                for t in 0..=pos {
                    let mut sum=0.;
                    for j in 0..head {sum+=q[qi+j]*half(state.keys[layer][t][ki+j]);}
                    scores[t]=sum/scale;
                }
                let max=scores[..=pos].iter().copied().fold(f32::NEG_INFINITY,f32::max);
                let mut sum=0.;
                for score in &mut scores[..=pos] {*score=libm::expf(*score-max);sum+=*score;}
                if !sum.is_finite() || sum<=0. {return None;}
                for t in 0..=pos {
                    let a=scores[t]/sum;
                    for j in 0..head {att[qi+j]+=a*half(state.values[layer][t][ki+j]);}
                }
            }
            let mut residual=[0.;D];self.mat(self.o+layer*D*D,&att,&mut residual)?;
            for i in 0..D {x[i]+=residual[i];}
            let z=self.rms(self.ff+layer*D,&x);
            let mut a=[0.;MAX_FF];let mut b=[0.;MAX_FF];let n=self.hidden;
            self.mat(self.w1+layer*D*n,&z,&mut a[..n])?;
            self.mat(self.w3+layer*D*n,&z,&mut b[..n])?;
            for i in 0..n {a[i]=(a[i]/(1.+libm::expf(-a[i])))*b[i];}
            self.mat(self.w2+layer*D*n,&a[..n],&mut residual)?;
            for i in 0..D {x[i]+=residual[i];}
        }
        let z=self.rms(self.norm,&x);let mut logits=[0.;V];
        self.mat(self.cls,&z,&mut logits)?;
        if logits.iter().any(|x|!x.is_finite()) {return None;}
        let mut best=0;
        for i in 1..V {if logits[i]>logits[best] {best=i;}}
        state.position+=1;
        Some(best)
    }
}
pub struct State {position:usize,keys:[[[u16;KV];CONTEXT];L],values:[[[u16;KV];CONTEXT];L]}
pub const KV_CACHE_BYTES:usize=2*L*CONTEXT*KV*core::mem::size_of::<u16>();
impl State {pub fn reset(&mut self){self.position=0;} pub const fn new()->Self {Self{position:0,keys:[[[0;KV];CONTEXT];L],values:[[[0;KV];CONTEXT];L]}}}
/// Decode one token from the legacy tokenizer file; no arbitrary prompt encoding yet.
pub fn piece(bytes:&[u8],id:usize)->Option<&[u8]> {
    if id>=V {return None;}
    let mut at=4usize;
    for i in 0..V {
        let len=i32::from_le_bytes(bytes.get(at+4..at+8)?.try_into().ok()?);
        let n=usize::try_from(len).ok()?;
        at=at.checked_add(8)?;
        let end=at.checked_add(n)?;
        let data=bytes.get(at..end)?;
        if i==id {return Some(data);}
        at=end;
    }
    None
}
pub fn generate(model:&Model<'_>,state:&mut State,tokenizer:&[u8],out:&mut [u8],steps:usize)->Option<usize> {
    let (mut token,mut used)=(1usize,0usize);
    for _ in 0..steps.min(CONTEXT) {
        token=model.step(state,token)?;
        if token==2 {break;}
        let mut p=piece(tokenizer,token)?;
        if used==0 && p.first()==Some(&b' ') {p=&p[1..];}
        let end=used.checked_add(p.len())?;
        out.get_mut(used..end)?.copy_from_slice(p);used=end;
    }
    Some(used)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn fp16_cache_size(){assert_eq!(KV_CACHE_BYTES,20480);assert_eq!(core::mem::size_of::<State>(),20488);}
    #[test] fn invalid_checkpoint(){assert!(Model::load(&[0;28]).is_none());}
    #[test] fn truncated_vocab(){assert!(piece(&[0;10],0).is_none());}
}
