//! Physical range reservation from the firmware memory map.
//! Does not map, clear or dereference physical addresses.
pub struct Frames<'a> {
    map: &'a [u8], stride: usize, index: usize, next: u64, end: u64,
}
impl<'a> Frames<'a> {
    pub fn new(map: &'a [u8], stride: usize) -> Option<Self> {
        if stride < 40 || map.len() % stride != 0 { return None; }
        // Reject overlapping conventional ranges, and malformed descriptors.
        let range = |e: &[u8]| -> Option<(u64,u64)> {
            let start = u64::from_le_bytes(e[8..16].try_into().ok()?);
            let pages = u64::from_le_bytes(e[24..32].try_into().ok()?);
            if start % 4096 != 0 { return None; }
            Some((start,start.checked_add(pages.checked_mul(4096)?)?))
        };
        for (i,e) in map.chunks_exact(stride).enumerate() {
            let (a,b) = range(e)?;
            if e[0..4] != 7u32.to_le_bytes() { continue; }
            for (j,other) in map.chunks_exact(stride).enumerate() {
                if i == j { continue; }
                let (c,d) = range(other)?;
                if a < b && c < d && a < d && c < b { return None; }
            }
        }
        Some(Self { map,stride,index:0,next:0,end:0 })
    }
    /// Reserve a contiguous run, excluding the first MiB. No free/reuse yet.
    pub fn reserve(&mut self, pages: u64) -> Option<u64> {
        if pages == 0 { return None; }
        let bytes = pages.checked_mul(4096)?;
        loop {
            if let Some(end) = self.next.checked_add(bytes) {
                if end <= self.end { let start=self.next; self.next=end; return Some(start); }
            }
            let e=self.map.get(self.index..self.index.checked_add(self.stride)?)?;
            self.index += self.stride;
            if e[0..4] != 7u32.to_le_bytes() { continue; }
            let start=u64::from_le_bytes(e[8..16].try_into().ok()?);
            let count=u64::from_le_bytes(e[24..32].try_into().ok()?);
            self.next=start.max(0x10_0000);
            self.end=start.checked_add(count.checked_mul(4096)?)?;
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn descriptor(kind:u32,start:u64,pages:u64)->[u8;40] {
        let mut a=[0;40]; a[..4].copy_from_slice(&kind.to_le_bytes());
        a[8..16].copy_from_slice(&start.to_le_bytes()); a[24..32].copy_from_slice(&pages.to_le_bytes()); a
    }
    #[test] fn reserve_disjoint() {
        let mut m=[0;120];
        m[..40].copy_from_slice(&descriptor(7,0,258));
        m[40..80].copy_from_slice(&descriptor(6,0x102000,2));
        m[80..].copy_from_slice(&descriptor(7,0x104000,4));
        let mut f=Frames::new(&m,40).unwrap();
        assert_eq!(f.reserve(2),Some(0x100000));
        assert_eq!(f.reserve(3),Some(0x104000));
        assert_eq!(f.reserve(1),Some(0x107000));
        assert_eq!(f.reserve(1),None);
    }
    #[test] fn reject_overlap() {
        let mut m=[0;80];
        m[..40].copy_from_slice(&descriptor(7,0x100000,4));
        m[40..].copy_from_slice(&descriptor(6,0x101000,1));
        assert!(Frames::new(&m,40).is_none());
    }
}
