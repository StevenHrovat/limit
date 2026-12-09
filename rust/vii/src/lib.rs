//! The vII codec of a symbolic layer, ported from `code/dmp_layered/vii.py` (`XorLeadCodec`, mode "prev").
//! Each column: x_i = v_i XOR v_{i-1} (v_{-1} = 0); keep only bit_length(x_i) bits (the leading zeros dropped).
//! Layout, MSB first: [n: 32 bits] then per column [n lengths of 7 bits][the kept bits]; zero padded to a byte.
//! Toy followed: StevenHrovat/im @ 6b37eb2, arsenal/core/ArsenalCore/Toy.lean (no XOR there; the XOR is Steven's sentence).

pub const LEN_BITS: u32 = 7;

pub struct BitWriter {
    pub buf: Vec<u8>,
    acc: u128,
    nacc: u32,
}

impl BitWriter {
    pub fn with_capacity(c: usize) -> Self {
        BitWriter { buf: Vec::with_capacity(c), acc: 0, nacc: 0 }
    }
    #[inline(always)]
    pub fn put(&mut self, v: u64, n: u32) {
        if n == 0 {
            return;
        }
        let v = if n == 64 { v } else { v & ((1u64 << n) - 1) };
        self.acc = (self.acc << n) | v as u128;
        self.nacc += n;
        if self.nacc >= 64 {
            self.nacc -= 64;
            self.buf.extend_from_slice(&((self.acc >> self.nacc) as u64).to_be_bytes());   // flush 8 bytes at once
            self.acc &= (1u128 << self.nacc) - 1;
        }
    }
    pub fn finish(mut self) -> Vec<u8> {
        while self.nacc >= 8 {
            self.nacc -= 8;
            self.buf.push((self.acc >> self.nacc) as u8);
        }
        if self.nacc > 0 {
            self.buf.push((self.acc << (8 - self.nacc)) as u8);
        }
        self.buf
    }
}

pub struct BitReader<'a> {
    data: &'a [u8],
    pos: usize, // bit position
}

impl<'a> BitReader<'a> {
    pub fn new(data: &'a [u8]) -> Self {
        BitReader { data, pos: 0 }
    }
    #[inline(always)]
    pub fn get(&mut self, n: u32) -> u64 {
        if n == 0 {
            return 0;
        }
        // read up to 64 bits starting at self.pos via a 128-bit window of 16 bytes
        let byte = self.pos >> 3;
        let off = (self.pos & 7) as u32;
        let w: u128 = if byte + 16 <= self.data.len() {
            u128::from_be_bytes(self.data[byte..byte + 16].try_into().unwrap())   // one unaligned load (fast path)
        } else {
            let mut w: u128 = 0;
            for k in 0..16 {
                let b = if byte + k < self.data.len() { self.data[byte + k] } else { 0 };
                w = (w << 8) | b as u128;
            }
            w
        };
        self.pos += n as usize;
        let v = (w << off) >> (128 - n);
        v as u64
    }
}

#[inline(always)]
fn bit_length(x: u64) -> u32 {
    64 - x.leading_zeros()
}

/// Encode equal-length columns (u64 bit patterns of the int64 values).
pub fn encode(cols: &[&[u64]]) -> Vec<u8> {
    let n = cols[0].len();
    let mut w = BitWriter::with_capacity(4 + n * cols.len() * 3);
    w.put(n as u64, 32);
    let mut xs: Vec<u64> = Vec::with_capacity(n);
    for c in cols {
        assert_eq!(c.len(), n);
        xs.clear();
        let mut prev = 0u64;
        for &v in c.iter() {
            xs.push(v ^ prev);
            prev = v;
        }
        for &x in &xs {
            w.put(bit_length(x) as u64, LEN_BITS);
        }
        for &x in &xs {
            w.put(x, bit_length(x));
        }
    }
    w.finish()
}

/// Decode into `ncols` columns.
pub fn decode(data: &[u8], ncols: usize) -> Vec<Vec<u64>> {
    let mut r = BitReader::new(data);
    let n = r.get(32) as usize;
    let mut out = Vec::with_capacity(ncols);
    let mut lens: Vec<u32> = vec![0; n];
    for _ in 0..ncols {
        for l in lens.iter_mut() {
            *l = r.get(LEN_BITS) as u32;
        }
        let mut col = Vec::with_capacity(n);
        let mut prev = 0u64;
        for &l in &lens {
            let v = r.get(l) ^ prev;
            col.push(v);
            prev = v;
        }
        out.push(col);
    }
    out
}

/// Every kept word starts with a 1 (nothing more to drop), as in vii.py `ultimate`.
pub fn ultimate(data: &[u8], ncols: usize) -> bool {
    let mut r = BitReader::new(data);
    let n = r.get(32) as usize;
    let mut lens = vec![0u32; n];
    for _ in 0..ncols {
        for l in lens.iter_mut() {
            *l = r.get(LEN_BITS) as u32;
        }
        for &l in &lens {
            if l > 0 && r.get(1) != 1 {
                return false;
            }
            if l > 1 {
                r.get(l - 1);
            }
        }
    }
    true
}

// ---- plain fixed-width baselines -------------------------------------------------------------------------------

/// plain-32: u32 for every column but the last (u64), little endian, column after column.
pub fn plain32_encode(cols: &[&[u64]]) -> Vec<u8> {
    let n = cols[0].len();
    let k = cols.len();
    let mut out = Vec::with_capacity(n * (4 * (k - 1) + 8));
    for c in &cols[..k - 1] {
        for &v in c.iter() {
            out.extend_from_slice(&(v as u32).to_le_bytes());
        }
    }
    for &v in cols[k - 1].iter() {
        out.extend_from_slice(&v.to_le_bytes());
    }
    out
}

pub fn plain32_decode(data: &[u8], ncols: usize) -> Vec<Vec<u64>> {
    let n = data.len() / (4 * (ncols - 1) + 8);
    let mut out = Vec::with_capacity(ncols);
    let mut p = 0;
    for _ in 0..ncols - 1 {
        let col: Vec<u64> = data[p..p + 4 * n].chunks_exact(4).map(|b| u32::from_le_bytes([b[0], b[1], b[2], b[3]]) as u64).collect();
        p += 4 * n;
        out.push(col);
    }
    out.push(data[p..p + 8 * n].chunks_exact(8).map(|b| u64::from_le_bytes(b.try_into().unwrap())).collect());
    out
}

pub fn plain64_encode(cols: &[&[u64]]) -> Vec<u8> {
    let n = cols[0].len();
    let mut out = Vec::with_capacity(n * 8 * cols.len());
    for c in cols {
        for &v in c.iter() {
            out.extend_from_slice(&v.to_le_bytes());
        }
    }
    out
}

pub fn plain64_decode(data: &[u8], ncols: usize) -> Vec<Vec<u64>> {
    let n = data.len() / (8 * ncols);
    (0..ncols)
        .map(|i| data[i * 8 * n..(i + 1) * 8 * n].chunks_exact(8).map(|b| u64::from_le_bytes(b.try_into().unwrap())).collect())
        .collect()
}

// ---- E0-TEXT-2 question grammar ---------------------------------------------------------------------------------

pub fn render_question(labels: &[&str]) -> String {
    format!("Which documents mention {}?", labels.join(", "))
}

/// Returns the labels, or None when the sentence is outside the grammar (labels are checked against `is_term`).
pub fn parse_question<'a>(s: &'a str, is_term: &dyn Fn(&str) -> bool) -> Option<Vec<&'a str>> {
    let body = s.strip_prefix("Which documents mention ")?.strip_suffix('?')?;
    let parts: Vec<&str> = body.split(", ").collect();
    if parts.iter().all(|p| !p.is_empty() && is_term(p)) {
        Some(parts)
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rotl(n: u32, x: u64) -> u64 {
        (2 * x) % (1u64 << n) + x / (1u64 << (n - 1))
    }
    fn rotr(n: u32, x: u64) -> u64 {
        x / 2 + (x % 2) * (1u64 << (n - 1))
    }

    #[test]
    fn toy_facts() {
        for b in 0..256u64 {
            assert_eq!(rotl(8, b) == 2 * b, b < 128); // moin_byte
            assert_eq!(rotr(8, rotl(8, b)), b); // rotl_never_smelly
        }
        for n in 1..=16u32 {
            for x in 0..(1u64 << n) {
                assert_eq!(rotl(n, x) == 2 * x, x < (1u64 << (n - 1))); // rotl_eq_double_iff
            }
        }
    }

    #[test]
    fn round_trip() {
        let mut s = 12345u64;
        let mut rnd = || {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s
        };
        for n in [0usize, 1, 2, 45, 1000] {
            let cols: Vec<Vec<u64>> = (0..5).map(|k| (0..n).map(|_| if k == 0 { 7 } else { rnd() >> (k * 12) }).collect()).collect();
            let refs: Vec<&[u64]> = cols.iter().map(|c| c.as_slice()).collect();
            let e = encode(&refs);
            assert_eq!(decode(&e, 5), cols);
            assert!(ultimate(&e, 5));
            assert_eq!(plain64_decode(&plain64_encode(&refs), 5), cols);
        }
        let ext: Vec<Vec<u64>> = (0..5).map(|_| vec![0, u64::MAX, 1 << 63, 0, 1]).collect();
        let refs: Vec<&[u64]> = ext.iter().map(|c| c.as_slice()).collect();
        assert_eq!(decode(&encode(&refs), 5), ext);
    }

    #[test]
    fn grammar() {
        let t = |x: &str| x.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit());
        let labs = ["what", "and", "networking"];
        let s = render_question(&labs);
        assert_eq!(s, "Which documents mention what, and, networking?");
        assert_eq!(parse_question(&s, &t).unwrap(), labs.to_vec());
        assert!(parse_question("Which documents mention a and b?", &t).is_none());
    }
}
