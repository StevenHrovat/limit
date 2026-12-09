# vETM pre-registration (written and committed before any run of these arms)

Date: 2026-12-09 (Europe/Berlin). Branch `dmp-layered`. Design: `docs/vETM-E0-CLM-design.md`.
Rule: nothing below is changed after the first run of the arms. A change after that is a **deviation**, listed in
DMP_REPORT.md under its own heading, with the reason. No threshold is tuned on results.

## 1. What was already known before this registration (to be honest about it)
* The first report's numbers (DMP_REPORT.md sections 4 and 5), including that the lexical identity check alone reaches
  0.997 / 1.000 / 1.000 on full LIMIT, so a symbolic arm is expected to score high.
* From a quick structure scan of the data (no retrieval was run): all 50,000 + 46 documents have the form
  "`<_id>` likes `<list>`." with `_id` equal to the name; there are no duplicate IDs; there is no case-only clash among
  attribute strings (1,848 distinct on full LIMIT, 1,067 on LIMIT-small); all 1,000 queries have the form
  "Who likes `<X>`?" and `<X>` is in the corpus's attribute set in every case; 2,637 documents contain non-ASCII text.
* Not known beforehand, and measured only in the run: how many documents have a tail that the grammar cannot split,
  how many aliases collide, how many units the clause-vector proposer gets wrong, and every recall of the new arms.

## 2. Data and metrics
* Datasets: full LIMIT (`data/limit`, 50,000 documents, 1,000 queries) and LIMIT-small (`data/limit-small`, 46 documents,
  1,000 queries). qrels as shipped.
* Metrics: Recall@2, Recall@10, Recall@100 via `metrics.recall_at` (pytrec_eval), mean over the 1,000 queries. Rankings
  are strict, ties broken by corpus order. A list shorter than k just returns fewer documents.
* Seeds and fixed settings: PhaseIM D=256 seed 0, MiniLM-L6-v2, PCA r=64 fitted on corpus clauses only, `threads` as
  available. Nothing is fitted on queries or qrels. All weights below are fixed here.

## 3. Registry and grammar (fixed here)
Exactly as in the design document, sections 2 and 3: kinds doc and attr, `LIMIT:DOC:<n>` and `LIMIT:ATTR:<n>`, aliases = case-fold
label, normalised key, normalised key with one trailing `s` removed (key >= 4 characters, not ending in `ss`), statuses
active / deprecated / merged / ambiguous (ambiguous = another attribute has the same normalised key). Grammar
E0-LIMIT-1. The registry is built from the corpus only, never from queries or qrels.
The registry hash is computed over canonical JSON (sorted keys, compact separators, UTF-8) and recorded in the .CLM.

## 4. Arms (all run on both datasets)
Every arm runs twice: **GG off** (plain in-process calls) and **GG on** (every hand-over a sealed, twice-checked
`GGMessage`; numeric spokes use the GG content channel of `gg.py`, symbolic messages carry IDs and integers).

| Arm | Spokes | Combination |
|---|---|---|
| **A1 E0-constructive (primary)** | proposers: `grammar` (document grammar, exact spans), `vii_proposer` (for each clause, the registry attr whose label vector, r=64, has the highest dot product with the clause vector; no similarity threshold; quote = the clause) ; judge; E0.claims | score(d) = 1 if E0.claims holds a PASS unit (d, attr(q)); else 0. Ranked by corpus order. A query that compiles to OPEN returns an empty list. |
| **A2 numeric hub** | `phase` (D=256 single vector, fac = clip(c,0,1)^2 over all documents), `vii_scorer` (clause vectors r=64, set-to-set max-sim, fac = clip(max,0,1)^2 over all documents), `identity` (closure flag: some clause contains every content token of the query; content-token rule of the first report) | score = fac_phase + fac_vii + closed (weights 1, 1, 1) |
| **A3 full vETM** | `phase`, `vii_scorer`, `claims` (A1's E0.claims, score 1 or 0) | score = fac_phase + fac_vii + claims_match (weights 1, 1, 1) |

No spoke may remove a candidate for another spoke: every numeric spoke scores all documents, and the hub keeps
the top 100 of the fused score. A1 is a set match.

**Ablations**, each GG off and on, on both datasets:
* A1: drop `grammar` (E0 built from `vii_proposer` units only); drop `vii_proposer` (E0 from `grammar` only).
* A2: drop `phase`; drop `vii_scorer`; drop `identity`.
* A3: drop `phase`; drop `vii_scorer`; drop `claims`.

The numeric spokes work from the compiled query's registry IDs (label rendered into "Who likes `<label>`?", then
encoded by that spoke's own IM). For queries that compile, this sentence equals the original query text, so A2 and A3
use the same query encodings as the earlier runs.

## 5. Baselines (taken from the first report, same data, same metric)
Full LIMIT, R@2 / R@10 / R@100:
* BM25 (k1=0.9, b=0.4): 0.928 / 0.946 / 0.965
* Clause vectors r=64 (vIIs alone): 0.961 / 0.967 / 0.970
* ColBERT answerai-colbert-small-v1 dim 96: 0.750 / 0.901 / 0.950
* Chained DMP-ETM with the single-vector door: 0.828 / 0.840 / 0.840 (GG content channels: 0.708 / 0.720 / 0.720)
* Without the door: 0.999 / 0.999 / 0.999

LIMIT-small: BM25 0.992 / 1.000 / 1.000; clause vectors r=64 0.983 / 0.997 / 1.000; ColBERT-96 0.987 / 1.000 / 1.000.
BM25 and the clause-vector baseline are re-run in the same script as a check. A difference of more than 0.001 from the numbers above is
reported as a discrepancy. The ColBERT rows are not re-run (memory) and are quoted from the first report.
Also reported, not a baseline: the paper's synonym version of LIMIT-small is not in this repo and is not tested.

## 6. Storage budget
Counted per document, averaged, in stored numbers (a number is a float or an integer, as in the first report), plus the shared registry.
* A1: 1 integer per verified unit (attr ID). With the audit trail (byte span start, end) 3 integers per unit. Both are reported.
* A2: phase 2D = 512 floats (GG: 511) + clause vectors 44 x 64 = 2,816 floats (GG: 44 x 63) + identity 76 integers.
* A3: A2 without `identity` + A1's units.
* The registry (labels + aliases, bytes of canonical JSON) is reported separately and divided by the number of documents.
* **Budget:** each arm must stay within 3,331 numbers per document (the chained design's full budget, floats only, from
  the first report), registry share included. That is a ceiling, not a target.

## 7. Integrity checks (a violation fails the run regardless of recall)
1. **Conservation.** For every proposer and dataset: proposed = PASS-new + PASS-duplicate + FAIL + OPEN. Counts are reported separately for FAIL and OPEN, by reason. Rejected units are written to `results/vetm-rejected-<dataset>.jsonl` (FAIL and OPEN, with reason). That
   file for the full run is large if the clause-vector proposer errs often. If it exceeds 50 MB, it is kept as the first 100,000 lines plus the exact counts,
   and the report says so.
2. **Independent re-check.** After the build, every unit in E0.claims is re-verified by separate straightforward code (does the
   byte span of the document equal the label of the attr ID, and is it a whole item) with no use of the judge. Zero disagreements allowed.
3. **Judge attack.** From the PASS units of each dataset, 10,000 units (or all, if fewer) are mutated with seed 0 in five ways (equal shares): span shifted by +1 byte; attr ID replaced by another; unknown ID; span
   extended to the whole clause with one other word; attr status set to deprecated in a copy of the registry. **Zero mutated units may PASS.**
   Also, the strict-JSON path: the same units serialised to JSON, with one injected duplicate key / one extra free-text field / a non-UTF-8 byte, must not PASS.
4. **GG parity.** For A1 the E0 built with GG on is byte-identical (same SHA-256 over the sorted unit list) to the one built with GG off,
   and recalls are equal. For the numeric spokes the report gives the difference between GG on and off.
5. **Registry.** The registry hash is stable on a rebuild. `.CLM` loads, and every vAPI message kind validates against its GG spec (tests).
6. **Query compile.** Count of queries resolved by label, by unique alias, OPEN (unresolved), OPEN (ambiguous). Round-trip law checked on all 1,000 queries.

## 8. Success and failure criteria
**Primary (A1), on each of full LIMIT and LIMIT-small, GG off and on:**
* **Success** requires all of: (a) R@2, R@10 and R@100 are each >= the BM25 value and >= the clause-vector value of section 5 (the
  larger of the two for each k), on full LIMIT; on LIMIT-small, the same with that dataset's numbers; (b) integrity checks 1 to 6 hold; (c) storage within budget.
* **Partial** if (b) and (c) hold and (a) holds for R@2 only, or only against BM25.
* **Failure** otherwise, and in particular if any integrity check is violated.

**A2:** success if full-LIMIT R@2, R@10 and R@100 are each >= BM25's. (This tests whether the parallel hub removes the failure of the chained design.)
**A3:** success if R@k >= max(A1, A2) - 0.005 for k = 2, 10, 100 on full LIMIT (the numeric spokes must not hurt the symbolic one).
**GG parity of the numeric spokes:** "lossless in practice" if each recall differs by <= 0.01 between GG off and on. Otherwise reported as a loss.
**Ablation reading rule:** a spoke counts as *contributing* if dropping it lowers R@2 on full LIMIT by more than 0.002. Otherwise it is reported as redundant on LIMIT.
All three outcomes (success, partial, failure) are reported in the DMP_REPORT.md section. A success here does not show that the DMP
view is better than an inverted index: LIMIT is solved by exact structure (the first report found the same), and that is said next to the table.

## 9. Diagnostics, no pass or fail
* **Effect of OPEN on recall (A1).** Count of (query, relevant document) pairs missing from E0's match for that query, split by whether that document has an OPEN unit. Also the registry size (entries by kind, aliases, bytes), the number of IDs
  resolved (queries and units), and the number that came out OPEN or FAIL, by reason.
* **Stress S1, query perturbation, full LIMIT only, A1 vs BM25 vs clause vectors r=64 (same perturbed text).** S1a: lower-case the term and read hyphens as spaces. S1b: S1a, and drop a trailing `s` by the alias rule
  (>= 4 characters, not ending in `ss`). Report recall and the OPEN counts. **Caveat registered now:** the aliases are made by the same rules as the perturbations, so S1 tests the
  alias mechanism, not semantic robustness. A true paraphrase test is not run (no data); A1 would score about 0 on it by construction.
* Wall time per query and per build, indicative only (shared box).

## 10. Predictions (not criteria; written to be checked)
* A1 reaches about 0.99 or higher on all three recalls on full LIMIT; losses come from OPEN tails and OPEN or ambiguous attributes.
* `vii_proposer` is redundant in A1 (dropping it changes R@2 by less than 0.002), and it contributes a visible number of FAIL units: the last clause of each
  document holds two attributes, so its quote is not an item.
* Dropping `grammar` lowers A1 clearly (the proposer that guesses cannot cover the last two items).
* A2 reaches about 0.99 or higher; of its spokes, `identity` contributes most. `phase` is redundant.
* GG on equals GG off exactly for A1, and within 0.01 for A2 and A3.
* S1: A1 stays close to its unperturbed value on S1a; S1b depends on plural collisions, and I expect a small loss from OPEN ambiguous aliases.

## 11. Commands (written before running)
```
python code/run_vetm_eval.py --dataset limit-small --out results/vetm-limit-small.json
python code/run_vetm_eval.py --dataset limit --out results/vetm-limit.json
python code/tests/test_vetm.py
python code/tests/test_gg.py
```
The optional Wikidata linking arm is **not** run: it needs live lookups, and the main run stays offline and deterministic.
