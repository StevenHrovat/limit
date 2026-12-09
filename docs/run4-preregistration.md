# Run 4 pre-registration: a Rust vII codec, the grammar fix, and an encoder at the GG door (Quora)

Written and committed **before any run 4 measurement**. Date 2026-12-09 (Europe/Berlin). Branch `dmp-layered`.
Steer (Steven, pt1214u): "To me it sounds like we need a custom, highly performant, language to embedding encoder. Maybe some custom
c/rust tooling just for the speed!" Everything concrete below is **my interpretation [I]**.

## Part A: the vII codec in Rust (`rust/vii`, no external crates)
* Port of `code/dmp_layered/vii.py` `XorLeadCodec` mode `prev` (XOR with the previous value in the column, then drop the leading zeros;
  7-bit length per word; layout [n: 32 bits][per column: n lengths][kept bits], MSB first). Toy: `StevenHrovat/im` @ `6b37eb2`,
  `arsenal/core/ArsenalCore/Toy.lean` (no XOR in the toy; the XOR is Steven's sentence). A CLI/bench binary (no pyo3: avoids network
  dependencies); Python and Rust exchange columns as little-endian int64 files.
* Units: the full LIMIT grammar units (2,250,000, 50,000 messages of 45), exported by Python, as in run 3.
* Baselines, written in Rust, same machine, release build (`-C opt-level=3`, default target):
  **plain-32**: fixed width, u32 for doc / attr / start / end and u64 for `qhash` (a 64-bit hash cannot fit 32 bits; deviation from the
  suggested "u32" stated here) = 24 bytes per unit; **plain-64**: all u64 = 40 bytes per unit (run 3's plain).
* Bars (pass / fail each):
  * **A1** zero round-trip violations on the full unit set, and the Rust code bytes are byte-identical to the Python codec's.
  * **A2** bytes per unit unchanged: 14.89 +- 0.01 (run 3: 14.889).
  * **A3** round-trip throughput (encode + decode, per-message granularity, median of 7) **within 2x of plain-32** (codec >= 0.5 x plain-32 units/s).
  * **A4** bytes moved: packed beats plain-32 in end-to-end time (encode + move + decode) when the bytes cross a link of 1 Gbit/s
    (125 MB/s), computed from the measured codec times and byte counts; also report the break-even bandwidth.
  * **A5** file scenario, measured: write the encoded stream to a file in `cache/`, fsync, read it back and decode; packed faster than plain-32.
  * Prediction: A1, A2 pass; A3 fails (plain is a memcpy); A4 passes; A5 uncertain (page cache).

## Grammar fix (E0-TEXT-2)
Run 3: 300 compile round-trip violations, all with the content token "and" against the " and " list separator.
Fix: `question ::= "Which documents mention " TERM {", " TERM} "?"` (comma list only, no " and "); a TERM is `[a-z0-9]+`, so it never
contains ", " or "?". Same render / parse in Python (`e0_text.py`) and Rust (`rust/vii`, `grammar` subcommand). Bar **G1**: zero
round-trip violations over the term lists of all 10,000 test and 5,000 dev queries, in both languages, and Rust output = Python output.

## Part B: an encoder at the GG door (Quora, BEIR test split, metrics as run 3)
* Idea [I]: E0 stays exact and judge-verified; the fuzziness lives only in the door. The door maps free wording to the nearest verified
  E0 entries and either resolves (to E0 IDs) or answers OPEN.
* Door index: one MiniLM (all-MiniLM-L6-v2) vector per E0 document, encoded from the document's verified passage (the text its claim units
  quote). Query: MiniLM vector of the query text. Nearest neighbour = cosine.
* **Resolution rule.** Candidates R = documents with cosine >= tau, at most 10, that also pass an E0 check: the document holds a judge-PASS
  unit for at least one content term of the query (E0-TEXT-2 compile, df <= 0.5 N). If R is non-empty the query is **resolved**,
  otherwise **OPEN** and it falls back to the numeric hub (Q3 of run 3).
* **Primary arm Q4**: resolved: score = 3 x 1[d in R] + fac_vii + fac_phase (run 3's rule: verified matches first, ordered by the numeric
  spokes); OPEN: fac_vii + fac_phase. Variant **Q4c** (reported, not the primary): R ordered by the door cosine instead.
* **tau** is chosen on the **dev split** (5,000 queries, BEIR `qrels/dev.tsv`) from {0.60, 0.62, ..., 0.98} by Q4 nDCG@10; the test split is
  run once with that tau. The door never reads qrels. Caveat to state: all-MiniLM-L6-v2's public training mix includes Quora duplicate
  data; this affects the Dense baseline equally and is not under our control.
* Fast path: int8 quantised door index (per-vector scale) with the same rule; report agreement with the float32 door (same R) and latency.
* Latency per query: MiniLM query encoding (batch 1, 4 threads) + door search; median and p95 over 1,000 test queries.
* GG: run 3 showed GG parity within 0.0007; run 4 runs GG off only (stated here to save about 25 minutes).
* Bars:
  * **B1** resolved fraction > 16.75 % (run 3).
  * **B2** on resolved queries, Q4 nDCG@10 >= 0.852 (Q3 on run 3's resolved subset); also reported: Q3 on Q4's own resolved subset.
  * **B3** overall nDCG@10: Q4 >= Q3 (0.851, run 3).
  * **B4 (the real win)** overall nDCG@10: Q4 > Dense MiniLM (0.875).
  * Prediction: B1 passes; B2 and B3 likely pass; B4 likely fails, because the door uses the same MiniLM vectors as Dense, so Q4 can at best
    reorder what Dense already finds.

## Resumability
Long steps write their outputs to `cache/run4/` (scores, rankings, embeddings) and skip a step whose output exists; logs in `logs/`.

## Amendment 1 (2026-12-09, before any run 4 measurement): Steven's chain-like autoencoder (t1215u / t1216u, relayed)
Steer: a "chain-like autoencoder" that shrinks each code to the shortest chain possible: residual stages, each encoding what the
previous ones missed, adaptive length, trained contrastively on Quora duplicate pairs from a train split, and a chain stops growing once
one more stage no longer changes which E0 entry it resolves to.

**Arm Q5, modest version run now [I]:**
* Residual quantisation chain over the MiniLM vectors of the E0 documents: up to S = 6 stages, 256 centroids each, each stage k-means
  (seed 0, 10 iterations, fitted on a fixed random sample of 100,000 corpus document vectors, corpus only) on the residual the previous
  stages left. Code of a vector = its chain of centroid numbers.
* Adaptive length (the stop rule): for a query, the chain stops at the first length k where the nearest E0 document to the
  reconstruction of k stages equals that of k + 1 stages (meaning no longer changes); at most S.
* Resolution: R = documents whose full chain starts with the query's adaptive prefix and that pass the same E0 term check as Q4
  (at most 10, by door cosine); non-empty -> resolved, else OPEN -> Q3. Scoring as Q4.
* Reported: mean chain length of the test queries; prefix sharing on **held-out pairs**: for the BEIR **test** qrels pairs
  (query, relevant document), the share whose codes share the first 1, 2, 3 stages, against random pairs; Quora nDCG@10 of Q5.
  No bar beyond reporting, except: Q5 nDCG@10 is compared with Q4 and Dense like B3 / B4.
* **Deviation from the steer, stated before running:** BEIR Quora has **no train split** (only dev and test qrels), so the stages are fitted
  without pairs (unsupervised), not contrastively. A contrastive chain needs a leak-free train set: the original Quora question-pairs release
  (http://qim.fs.quoracdn.net/quora_duplicate_questions.tsv) contains the pairs BEIR's dev and test are built from, so it would need an
  ID-level filter against the dev and test qrels first. **The contrastive chain is pre-registered as the next step (run 5)**, with that filter.
