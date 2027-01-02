#![no_std]

/// Scalar reference kernel: signed int8 dot with a wide accumulator.
pub fn dot_i8(a: &[i8], b: &[i8]) -> Option<i64> {
    if a.len() != b.len() { return None; }
    a.iter().zip(b).try_fold(0i64, |sum, (&x, &y)| {
        sum.checked_add(i64::from(x) * i64::from(y))
    })
}

/// Deterministic argmax; ties select the lowest token ID.
pub fn greedy(logits: &[i64]) -> Option<usize> {
    let mut best = None;
    for (id, &score) in logits.iter().enumerate() {
        if best.map_or(true, |(_, value)| score > value) {
            best = Some((id, score));
        }
    }
    best.map(|(id, _)| id)
}

/// Limit generation before writing to context storage.
pub fn generation_budget(capacity: usize, prompt: usize, reserve: usize, requested: usize) -> Option<usize> {
    Some(requested.min(capacity.checked_sub(prompt)?.checked_sub(reserve)?))
}

/// Allocation-free synthetic autoregressive model.
/// Rows are transition logits for each previous token, not trained LLM weights.
pub fn generate_transitions<const V: usize>(
    model: &[[i8; V]; V], start: usize, eos: usize, output: &mut [usize],
) -> Option<usize> {
    if start >= V || eos >= V { return None; }
    let mut previous = start;
    let mut count = 0;
    for slot in output {
        let row = &model[previous];
        let mut logits = [0i64; V];
        for (i, &weight) in row.iter().enumerate() { logits[i] = i64::from(weight); }
        let next = greedy(&logits)?;
        *slot = next;
        count += 1;
        if next == eos { break; }
        previous = next;
    }
    Some(count)
}

/// Count conventional UEFI pages only. Do not treat this as an allocator:
/// the live stack, loader, tables and firmware regions must remain reserved.
pub fn conventional_pages(map: &[u8], stride: usize) -> Option<u64> {
    if stride < 40 || map.len() % stride != 0 { return None; }
    let mut pages = 0u64;
    for entry in map.chunks_exact(stride) {
        let kind = u32::from_le_bytes(entry[0..4].try_into().ok()?);
        if kind == 7 {
            let count = u64::from_le_bytes(entry[24..32].try_into().ok()?);
            pages = pages.checked_add(count)?;
        }
    }
    Some(pages)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn dot() {
        assert_eq!(dot_i8(&[-128, 127], &[-128, 127]), Some(32513));
        assert_eq!(dot_i8(&[1], &[]), None);
    }
    #[test] fn selection() {
        assert_eq!(greedy(&[-9, -1, -1]), Some(1));
        assert_eq!(greedy(&[]), None);
    }
    #[test] fn budget() {
        assert_eq!(generation_budget(64, 32, 8, 100), Some(24));
        assert_eq!(generation_budget(10, 11, 0, 1), None);
        assert_eq!(generation_budget(10, 9, 2, 1), None);
    }
    #[test] fn generation() {
        let model = [[0, 10, 0], [0, 0, 10], [0, 0, 10]];
        let mut output = [0; 8];
        assert_eq!(generate_transitions(&model, 0, 2, &mut output), Some(2));
        assert_eq!(&output[..2], &[1, 2]);
        assert_eq!(generate_transitions(&model, 3, 2, &mut output), None);
        assert_eq!(generate_transitions(&model, 0, 2, &mut output[..1]), Some(1));
    }
    #[test] fn memory_map() {
        let mut map = [0u8; 96];
        map[0..4].copy_from_slice(&7u32.to_le_bytes());
        map[24..32].copy_from_slice(&12u64.to_le_bytes());
        map[48..52].copy_from_slice(&6u32.to_le_bytes());
        map[72..80].copy_from_slice(&99u64.to_le_bytes());
        assert_eq!(conventional_pages(&map, 48), Some(12));
        assert_eq!(conventional_pages(&map[..95], 48), None);
        assert_eq!(conventional_pages(&map, 32), None);
    }
}

pub mod memory;
pub mod pci;
#[cfg(feature = "real-model")]
pub mod transformer;

pub mod gguf;

pub mod accelerator_memory;
pub mod iommu;

pub mod dma_tables;
pub mod vram_aperture;

pub mod paging;
pub mod gpu_queue;
