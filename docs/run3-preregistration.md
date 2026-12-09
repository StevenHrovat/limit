# Run 3 pre-registration: explicit vII codecs, the leading-zero toy, and a paraphrase test (Quora)

Written and committed **before any run 3 measurement**. Date 2026-12-09 (Europe/Berlin). Branch `dmp-layered`.
Same rules as `docs/vETM-preregistration.md`: nothing below changes after the first run; a change is a listed deviation.

## 0. Steven's definitions (confirmed 2026-12-09, relayed by Moin; they supersede my earlier readings)
* [S] "vIIs are the defined encoding/decoding pattern for each hyper layer." "An IM wire contract should be roughly a vII."
* [S] "Hyper-Layering takes advantage of the uniqueness of binary, that lets you encode meaning through an XOR and compress it to its
  ultimate state by dropping the leading 0. This enables lightning fast transcode, as our toy shows."
* [S] "The GG-Channel is the one door per layer to the root E0 ETM."

**The toy I follow** (searched `/workspace/repos` for "toy", XOR and leading zero): `StevenHrovat/im`, file
`arsenal/core/ArsenalCore/Toy.lean` (commit `6b37eb2`, 2026-11-26), with its Mathlib twin `arsenal/Arsenal/Toy.lean` and
`arsenal/Arsenal/Decode.lean`. What it states: `rotl n x = (2x) mod 2^n + x / 2^(n-1)`; "rotating an n-bit word left is an exact
doubling exactly when its leading bit is 0" (`rotl_eq_double_iff`), decided on all 256 bytes (`moin_byte`); "a bit rotation is never
smelly" (`rotl_never_smelly`: `rotr 8 (rotl 8 b) = b`); and in `Decode.lean`, a state is *smelly* when `dec (enc x) != x`, and a decoder is never
smelly exactly when it is a left inverse (`never_smelly_iff`); every hash makes every decoder smelly somewhere (`hash_smelly`).
**There is no XOR in the toy** (no match for "xor" in `arsenal/`). The XOR step below is taken from Steven's sentence, not from the toy. [I]

## 1. The vII codec of each layer [I, following the toy]
* Symbolic layers (the claim proposers and the claims spoke): a claim is a tuple of non-negative integers (registry numbers, byte offsets).
  `encode`: each integer `v` is XORed with the layer's key `k` (a fixed 63-bit integer per layer and field, derived from the SHA-256 of the
  layer id, so each layer has its own code), then **its leading zeros are dropped**: only its `bit_length` bits are kept, after a 6-bit
  length. Layout: column-wise, [count, 32 bits][all 6-bit lengths][all payload bits], packed into bytes. `decode` reads the lengths,
  gathers the bits, and XORs the key back. Dropping stops at the first 1, which is the toy's condition: the remaining word's leading bit is 1, so
  a further left rotation is no longer a doubling (`rotl_eq_double_iff`); this is checked in the tests.
* Numeric layers (phase, clause vectors): `encode(E0 claim)` = the layer's IM applied to the claim's canonical sentence (LIMIT: "Who
  likes <label>?"; Quora: the registry label of the query entry), giving the layer code (the GG content vector of `gg.py`). `decode(layer
  code)` = the registry entry whose own code is nearest (largest dot product / GG composition). This decoder can be smelly; the rate is
  measured, not assumed.
* **The door.** Each layer has exactly one `Gate` (its GG door to E0); every message to or from that layer passes it. Symbolic claim
  units cross the door as a new GG kind `claim_code` (the codec's bytes, `uint8[1]`), are decoded on the E0 side, then judged. `GG_VERSION` 4.
* Round-trip tests: `decode(encode(x)) == x` for every LIMIT E0 unit (2,250,000) and every Quora E0 unit (zero smelly allowed for the
  symbolic codec); the toy's facts re-checked in Python on all bytes (`moin_byte`, `rotl_never_smelly`) and `rotl_eq_double_iff` for every
  word of 1 to 16 bits.
* **Speed, honestly.** On the same units: (a) XOR + leading-zero codec (numpy, vectorised), (b) the plain baseline, fixed-width int64
  `tobytes` / `frombuffer` with no XOR, (c) JSON per unit. Median of 5 repetitions, encode and decode separately, units per second and bytes
  per unit. **Criterion:** the codec counts as faster than plain only if its encode + decode throughput is >= that of (b). Prediction: it is
  smaller than (b) and slower than (b), and faster than (c).

## 2. LIMIT, run 3 (refactor check)
The arms of `docs/vETM-preregistration.md` are re-run with the codecs and doors in place (GG on now sends `claim_code`).
**Criterion:** every recall and every E0 SHA-256 equals run 2 (`results/vetm-limit*.json`, commit `84d63a0`). Anything else is reported as a regression.

## 3. The paraphrase test: BEIR Quora (chosen)
* **Why:** it is the duplicate-question set: relevant documents are questions with the same meaning in other words (the Quora release
  page's own example: "What is the most populous state in the USA?" / "Which state in the United States has the most people?").
  Its download is small (15.9 MB zip, MD5 `18fb154900ba42a600f84b839c173167`, equal to the BEIR README), the texts are short, and it has an
  established BM25 baseline: BEIR (Thakur et al., arXiv 2104.08663 v4) Table 2, BM25 nDCG@10 = 0.789; Table 9, BM25 Recall@100 = 0.973.
  Size: 522,931 documents, 10,000 test queries, 15,675 test qrels (1.6 per query). It is not small in documents; the alternative
  CQADupStack (Apache 2.0) ships only as one 5.3 GB archive here.
* **License:** Quora's release page: "subject to our Terms of Service, allowing for non-commercial use". BEIR does not report a licence for
  Quora (its Appendix E). Use here: non-commercial research, data **not committed** to the repository (downloaded into `cache/`, gitignored).
* Evaluation as BEIR: test split, `ignore_identical_ids` (a document with the query's own id is removed from its ranking). Metrics:
  nDCG@10 and Recall@100 (the BEIR tables), also Recall@2 and Recall@10.

### 3.1 E0 for natural text (grammar E0-TEXT-1) [I]
* Registry: `QUORA:DOC:<n>` (label = BEIR id), `QUORA:TERM:<n>` (label = a lower-case ASCII token `[a-z0-9]+`, from `[A-Za-z0-9]+` runs in the
  corpus; aliases: the plural rule of E0-LIMIT-1), and per query `QUORA:QUERY:<n>` (label = the query text; the query part has its own hash).
* Grammar: `claim ::= DOC " mentions " TERM "."`, `question ::= "Which documents mention " TERM {", " TERM} [" and " TERM] "?"`.
* Proposer `token`: one unit per distinct (document, term), quoting the first occurrence's byte span. Judge (raredx pattern, adapted): schema,
  ID (unknown FAIL; non-active OPEN), quote bytes equal, the span is a whole ASCII alphanumeric run, and its lower case equals the term label
  (PASS) or a unique alias (PASS) or several (OPEN); else FAIL.
* Query compile (the compiler's vII): content terms = distinct tokens of the query with document frequency <= 0.5 of the corpus.
  **Resolved** when every content term resolves to an active TERM (exact or unique alias) and at least one document other than the query
  itself has verified units for **all** of them (set M). Otherwise **OPEN** (reason: unresolved term / ambiguous / no content term / empty M),
  and the query **falls back** to the numeric spokes, each through its own door.

### 3.2 Arms (Quora test, 10,000 queries)
| Arm | What |
|---|---|
| BM25 | `baselines.BM25` (k1 = 0.9, b = 0.4, same tokeniser as before) |
| Dense | all-MiniLM-L6-v2, one 384-d vector per document and query (cosine) |
| Q1 E0 alone | resolved queries: M in corpus order; OPEN queries: empty list |
| Q2 vETM | resolved: score = 3 x claims + fac_vii + fac_phase (claims in {0,1}, so verified matches come first, ordered by the numeric spokes); OPEN: fac_vii + fac_phase (fallback) |
| Q3 numeric hub | fac_vii + fac_phase for every query (no E0) |
| Q2 drop phase / drop vii_scorer | ablations |
Spokes: `vii_scorer` = clause vectors from MiniLM at full dimension (r = 384, PCA basis = rotation fitted on corpus clauses), max-sim over a document's clauses, fac = clip(c,0,1)^2;
`phase` = PhaseIM D = 256. Numeric spokes encode the query's registry label (its text) with their own IM, at the hub side; the text never crosses a door.
GG: Q2 is run with GG off and GG on; the other arms GG off.

### 3.3 Criteria (Quora)
* **P1 viability (primary):** **success** if Q2 >= our BM25 and >= Dense on both nDCG@10 and Recall@100; **partial** if it beats one of
  the two on both metrics; **failure** otherwise.
* **P2 does E0 help on paraphrases?** Q2 minus Q3 in nDCG@10: helps if > +0.005, hurts if < -0.005, else neutral.
* **Integrity:** conservation of units; judge attack (10,000 mutations of five kinds, as before, plus the JSON path): 0 PASS;
  symbolic round trip 0 smelly; GG parity of Q2 within 0.005 on every metric.
* **Diagnostics (no criterion):** share of queries resolved / OPEN by reason; recall and nDCG of Q2, Q3, BM25 and Dense on the resolved and on the
  fallback subsets; registry size; units; judge counts; build and query time.
* Also quoted, not re-run: BEIR's published BM25 (0.789 / 0.973) and TAS-B dense (nDCG@10 0.835, Recall@100 0.986, same tables).

### 3.4 Predictions (not criteria)
* Most queries fall back: resolution (all content terms in one verified document) is rare for paraphrases. I expect under 30 % resolved.
* Q2 is close to Q3, possibly slightly worse (M can put non-duplicates that share every word first).
* Dense beats BM25 on nDCG@10 here; Q3 sits near Dense. P1 is therefore at best partial.
* The XOR + leading-zero codec is smaller and slower than fixed-width int64.

## 4. Commands (written before running)
```
python code/tests/test_vetm.py && python code/tests/test_vii.py && python code/tests/test_gg.py
python code/run_vetm_eval.py --dataset limit-small --out results/run3-limit-small.json
python code/run_vetm_eval.py --dataset limit --out results/run3-limit.json
python code/bench_vii.py --out results/run3-codec-bench.json
python code/run_quora_eval.py --out results/run3-quora.json
```

## Amendment 1 (2026-12-09, before any LIMIT-full, benchmark or Quora measurement; only the limit-small refactor check had run)
* **XOR reference.** XOR with a full-width random 64-bit layer key sets the high bits of almost every word, so there would be no
  leading zeros left to drop. The main codec therefore XORs each value with **the previous value in its column** (the first with 0;
  the pattern of XOR-based time-series compression, e.g. Gorilla, Pelkonen et al., VLDB 2015) and then drops the leading zeros
  (mode `prev`). The key variant of section 1 is kept as mode `key` and measured in the benchmark too. Both are lossless.
  [I] Neither is from the toy (which has no XOR).
* **Length field**: 7 bits per word (0..64), since `qhash` is a signed 64-bit hash whose bit pattern can use all 64 bits.
* **Benchmark granularity**: the door's real messages are one document's batch (45 units in LIMIT), so speed is measured per
  message (all 50,000 LIMIT documents' grammar units) and in bulk (chunks of 65,536 units); the criterion of section 1 applies to both.
* The limit-small refactor check (`results/run3-limit-small.json`) had already run: all 24 recall rows, the E0 hashes and the stress block
  equal run 2. That is consistent with section 2 and changes nothing here.
