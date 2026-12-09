//! vii bench <units_dir> <reps> <file_dir>   -> JSON on stdout
//! vii grammar <labels.txt> <lists.txt> <python_sentences.txt>  -> JSON on stdout
use std::fs;
use std::hint::black_box;
use std::io::{Read, Write};
use std::time::Instant;
use vii::*;

fn read_u64(p: &str) -> Vec<u64> {
    let b = fs::read(p).expect(p);
    b.chunks_exact(8).map(|c| u64::from_le_bytes(c.try_into().unwrap())).collect()
}

fn median(mut v: Vec<f64>) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[v.len() / 2]
}

type Enc = fn(&[&[u64]]) -> Vec<u8>;
type Dec = fn(&[u8], usize) -> Vec<Vec<u64>>;

fn bench(dir: &str, reps: usize, fdir: &str) {
    let names = ["doc", "attr", "start", "end", "qhash"];
    let cols: Vec<Vec<u64>> = names.iter().map(|f| read_u64(&format!("{}/{}.i64", dir, f))).collect();
    let offs = read_u64(&format!("{}/offsets.u64", dir));
    let pyc = fs::read(format!("{}/python_codes.bin", dir)).unwrap();
    let pyo = read_u64(&format!("{}/python_code_offsets.u64", dir));
    let nmsg = offs.len() - 1;
    let n_units = *offs.last().unwrap() as usize;
    let msgs: Vec<Vec<&[u64]>> = (0..nmsg)
        .map(|m| cols.iter().map(|c| &c[offs[m] as usize..offs[m + 1] as usize]).collect())
        .collect();
    // identity with Python + round trip + ultimate
    let mut identical = 0usize;
    let mut violations = 0usize;
    let mut ult = true;
    let mut packed_bytes = 0usize;
    for (m, cs) in msgs.iter().enumerate() {
        let e = encode(cs);
        packed_bytes += e.len();
        if e[..] == pyc[pyo[m] as usize..pyo[m + 1] as usize] {
            identical += 1;
        }
        let d = decode(&e, 5);
        if d.iter().zip(cs.iter()).any(|(a, b)| a.as_slice() != *b) {
            violations += 1;
        }
        ult &= ultimate(&e, 5);
    }
    let codecs: [(&str, Enc, Dec); 3] = [("xor-lead prev", encode, decode), ("plain-32", plain32_encode, plain32_decode),
                                         ("plain-64", plain64_encode, plain64_decode)];
    let mut rows = Vec::new();
    for (name, enc, dec) in codecs.iter() {
        let (mut te, mut td, mut tf) = (Vec::new(), Vec::new(), Vec::new());
        let mut bytes = 0usize;
        let mut bad = 0usize;
        for _ in 0..reps {
            let t = Instant::now();
            let codes: Vec<Vec<u8>> = msgs.iter().map(|cs| enc(cs)).collect();
            te.push(t.elapsed().as_secs_f64());
            black_box(&codes);
            let t = Instant::now();
            let back: Vec<Vec<Vec<u64>>> = codes.iter().map(|c| dec(c, 5)).collect();
            td.push(t.elapsed().as_secs_f64());
            black_box(&back);
            bytes = codes.iter().map(|c| c.len()).sum();
            bad = back.iter().zip(msgs.iter()).filter(|(b, cs)| b.iter().zip(cs.iter()).any(|(a, c)| a.as_slice() != *c)).count();
            // file scenario: encode, write with u32 length prefixes, fsync, read back, decode
            let path = format!("{}/stream-{}.bin", fdir, name.replace(' ', "_"));
            let t = Instant::now();
            let codes: Vec<Vec<u8>> = msgs.iter().map(|cs| enc(cs)).collect();
            {
                let mut f = fs::File::create(&path).unwrap();
                let mut buf = Vec::with_capacity(bytes + 4 * nmsg);
                for c in &codes {
                    buf.extend_from_slice(&(c.len() as u32).to_le_bytes());
                    buf.extend_from_slice(c);
                }
                f.write_all(&buf).unwrap();
                f.sync_all().unwrap();
            }
            let mut raw = Vec::new();
            fs::File::open(&path).unwrap().read_to_end(&mut raw).unwrap();
            let mut p = 0;
            let mut got = 0usize;
            while p < raw.len() {
                let l = u32::from_le_bytes(raw[p..p + 4].try_into().unwrap()) as usize;
                let d = dec(&raw[p + 4..p + 4 + l], 5);
                got += d[0].len();
                p += 4 + l;
            }
            tf.push(t.elapsed().as_secs_f64());
            assert_eq!(got, n_units);
            let _ = fs::remove_file(&path);
        }
        let (e, d, f) = (median(te), median(td), median(tf));
        rows.push(format!(
            "{{\"codec\":\"{}\",\"bytes_total\":{},\"bytes_per_unit\":{:.4},\"encode_s\":{:.6},\"decode_s\":{:.6},\"roundtrip_units_per_s\":{:.1},\"file_roundtrip_s\":{:.6},\"wrong_messages\":{}}}",
            name, bytes, bytes as f64 / n_units as f64, e, d, n_units as f64 / (e + d), f, bad));
    }
    println!("{{\"units\":{},\"messages\":{},\"reps\":{},\"rust_codes_identical_to_python\":{},\"roundtrip_violations\":{},\"all_words_leading_one\":{},\"packed_bytes\":{},\"rows\":[{}]}}",
             n_units, nmsg, reps, identical, violations, ult, packed_bytes, rows.join(","));
}

fn grammar(labels: &str, lists: &str, pysent: &str) {
    let labs: Vec<String> = fs::read_to_string(labels).unwrap().lines().map(|s| s.to_string()).collect();
    let set: std::collections::HashSet<&str> = labs.iter().map(|s| s.as_str()).collect();
    let is_term = |x: &str| set.contains(x);
    let py: Vec<String> = fs::read_to_string(pysent).unwrap().lines().map(|s| s.to_string()).collect();
    let (mut n, mut viol, mut same) = (0usize, 0usize, 0usize);
    for (i, line) in fs::read_to_string(lists).unwrap().lines().enumerate() {
        let ids: Vec<usize> = line.split_whitespace().map(|x| x.parse().unwrap()).collect();
        if ids.is_empty() {
            continue;
        }
        n += 1;
        let l: Vec<&str> = ids.iter().map(|&t| labs[t - 1].as_str()).collect();
        let s = render_question(&l);
        if s == py[i] {
            same += 1;
        }
        match parse_question(&s, &is_term) {
            Some(back) if back == l => {}
            _ => viol += 1,
        }
    }
    println!("{{\"term_lists\":{},\"rust_roundtrip_violations\":{},\"rust_render_equals_python\":{}}}", n, viol, same);
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a.get(1).map(|s| s.as_str()) {
        Some("bench") => bench(&a[2], a[3].parse().unwrap(), &a[4]),
        Some("grammar") => grammar(&a[2], &a[3], &a[4]),
        _ => eprintln!("usage: vii bench <units_dir> <reps> <file_dir> | vii grammar <labels> <lists> <python_sentences>"),
    }
}
