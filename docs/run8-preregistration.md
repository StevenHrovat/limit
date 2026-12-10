# Run 8 pre-registration: answer-first storage (ingest-time sorting), E0-ASK-2 records

Written and committed **before any run 8 measurement** (no dev number, no test number). Date 2026-12-10 (Europe/Berlin).
Idea: Steven, t1239u (relayed): "store the facts straight in a 'DMP-native answer first format', so that information already enters well
sorted". Operators as in `docs/asking-operators.md` (`,` commutative inside a sentence, `:` relates full sentences "A, from there follows B",
`!` states, `?` asks, `.` contains, `;` decidability edge). The interpretation below is ours [I].

## Why (what run 7 showed)
Run 7 compressed each question to a 6-code chain at query time and lost candidates (chain recall@100 0.748 vs Dense 0.925; SciFact 0.5324 vs
Dense 0.6451). Its side arm, Dense top-100 re-scored by the verified overlap check, beat Dense on SciFact (0.657) and NFCorpus (0.322) but
was only a diagnostic and was hurt by stop-word removal on Quora. Run 8 asks: **if the sorting is done once at ingest, does anything beat Dense?**

## Method
**Ingest (once per document, no query involved).** Tokens as everywhere (`toks`: ASCII `[A-Za-z0-9]+`, lower-cased). E0 gives, as in runs 3-7,
one judge-verified unit "DOC mentions TERM" per distinct (document, term). From the document text:
* Sentences: split the text at `(?<=[.!?])\s+` (and at line breaks); a sentence with no token is dropped.
* **Head** (the answer first): the K distinct labels of the document with the highest tf x idf, ties by label (idf as in run 7:
  `ln(1 + (N - df + 0.5) / (df + 0.5))`, df = E0 document frequency). K is a grid value (8 or 16).
* **Record** (text in grammar E0-ASK-2): `HEAD! : S1! : S2! : ...` where HEAD is the stated head labels (`."a" , ."b" , ...`) and Si the stated
  label set of the i-th sentence (all distinct tokens of the sentence, **stop words kept**, in first-occurrence order). `,` order carries no
  meaning (tested), `:` order does: the head comes first, the details follow from it.
* The record text is **written to a store file** (gzip) next to the unchanged full text. Retrieval reads only what is **parsed back from that
  store file**, never the in-memory build.
* Meta-facts in this run are the head and the sentence structure only. The run-7 chain codes are not stored (run 7: the shared-stage key barely
  mattered, within 0.002).

**Asking (per question, nothing is compressed).** The question's tokens, **question words kept, no stop-word list**, are the posed labels Q
(tokens with df = 0 in the corpus are the residue after `;`, they match nothing and are left out of every sum below). Query text: `."t1" , ."t2" , ... ; residue?`.
1. Candidates: Dense top-100 (MiniLM `all-MiniLM-L6-v2`, whole question vs whole document, exact search; same code as runs 5-7). Recall@100 of
   run 8 is therefore Dense's recall@100 by construction.
2. Verification against the stored records. With w_t = idf(t), W = sum of w_t over Q (if W = 0 the Dense order stays):
   * V_d = (sum of w_t over Q that d holds in any record sentence) / W
   * H_d = (sum of w_t over Q in the head of d) / W
   * S_d = max over sentences s of d of (sum of w_t over Q in s) / W   (best single stated sentence)
3. Fusion (fixed rule): `score = cos(q, d) + lambda * (aV*V + aH*H + aS*S)`; ranking by score descending, ties by Dense order.
4. Self-match rule: on ArguAna a query is also a document in the corpus (same id). As in BEIR's evaluator (ignore identical ids), the document
   with the same id as the query is removed from **every** method's ranking before the top-100 is taken. FiQA has no such overlap.

**Rule grid** (fixed here): (aV, aH, aS) in {V=(1,0,0), H=(0,1,0), S=(0,0,1), VS=(.5,0,.5), HS=(0,.5,.5), VHS=(1/3,1/3,1/3)};
lambda in {0.02, 0.05, 0.1, 0.2, 0.4, 0.8}; K in {8, 16} (only matters when aH > 0). Plus "off" (lambda = 0, which is Dense).
**Selection on dev data only**, never on the two test sets: for each configuration, the mean over three dev sets of
(nDCG@10 of the configuration - nDCG@10 of Dense): **SciFact train** (run 7's smoke split; no choice was made from it then), **NFCorpus dev**,
**FiQA dev**. The best mean wins; ties go to the smaller lambda, then to the grid order above. If the best mean is <= 0 the rule is "off" and
run 8 equals Dense (the bars then fail, and that is reported as such). The chosen configuration is written to `results/run8-config.json` and
**committed before any test question is run**; the test mode of the runner refuses to start if that file is not committed. The same
selection restricted to the V mix gives the query-time-only fusion arm A3.

## Data
* **FiQA-2018** (BEIR): 57,638 documents; test 648 questions (primary); dev 500 (selection only).
* **ArguAna** (BEIR): 8,674 documents; test 1,406 questions (primary); it has no dev split, so its rule comes from the three dev sets above only.
* Both are new to this project (no earlier run touched them). Fallback to SciDocs only if one of them were impractical; not needed (both downloaded
  and counts match BEIR: 57,638 / 8,674 documents, 1,406 ArguAna queries). Source files: `mteb/fiqa`, `mteb/arguana` corpus and queries and
  `BeIR/fiqa-qrels`, `BeIR/arguana-qrels` on the Hugging Face hub, because the BEIR server was not reachable from this box (TLS error); cached
  under `cache/beir/` (not committed, licences not checked here).
* Each test split is run once. Metrics: nDCG@10 (primary), Recall@10, Recall@100 (pytrec_eval, `run6_ask.evaluate`).

## Arms (all on the same test questions, same evaluation code)
| Arm | What |
|---|---|
| BM25 | our BM25 (k1 0.9, b 0.4), run 6/7 code |
| Dense | MiniLM, whole question vs whole document, exact top-100 |
| A2 run-7 side arm | exactly run 7's `dense_candidates` arm: keywords with the run-7 stop-word list removed, idf-weighted E0 overlap first, then shared chain stages, then Dense score (chain fitted per corpus with run 7's procedure) |
| A3 query-time fusion | the fusion rule restricted to the V mix (word-set overlap, question words kept), lambda chosen on the same dev sets: checking at query time only, no ingest structure |
| **R8** | the dev-chosen configuration over the stored answer-first records |
| ablation (post-selection, labelled) | at the chosen lambda and K: V-only, H-only, S-only on test, to see where any gain comes from. Not used for any choice |

## Bars
* **R1 (store/parser)**: 0 violations over every stored record of the FiQA and ArguAna corpora, and also of the three dev corpora (reported
  separately). A violation: the stored text does not parse; does not render back to itself; its meaning changes when the `,` sides of each
  sentence are shuffled (seed 8); or a stated label is not a judge-verified E0 unit of that document ("DOC mentions TERM"). The same for
  every question text of the test and dev splits used.
* **R2 (win, FiQA)**: R8 nDCG@10 > Dense nDCG@10 on FiQA test. Strict, point estimate (as in run 7).
* **R3 (win, ArguAna)**: R8 nDCG@10 > Dense nDCG@10 on ArguAna test.
* **Reported, not bars**: R8 vs BM25, A2 and A3 per dataset; paired bootstrap 95 % interval (10,000 resamples over questions, seed 8) of
  R8 - Dense, R8 - A2, R8 - A3 (nDCG@10); storage size and ingest time; latency of the fusion step per question.
* **Verdict rule for "answer-first storage helps"** (fixed now): *yes* only if R2 and R3 both pass **and** R8 > A3 and R8 > A2 on both sets, with the
  R8 - Dense intervals not straddling 0 on at least one set. *No* if neither R2 nor R3 passes. Anything between is reported as *partly / not shown*.
  A pass that A3 matches means the gain comes from the query-time check, not from the ingest-time sorting.

## Predictions (written before running)
R1 passes. FiQA: BM25 is far below Dense here in public numbers (about 0.24 vs 0.37), so lexical evidence is weak; I expect R8 within +-0.01 of
Dense and R2 about a coin flip. ArguAna: the answer is a counter-argument that shares topic words with the question, so the sentence-level
check S may help, but BM25 is also below Dense there; R3 about a coin flip. I expect R8 and A3 to be close (difference below 0.005 nDCG@10), i.e. the ingest-time
sorting adds little beyond the query-time check. A strong gain (> +0.02 on both sets) would surprise me. Anything tried after seeing test numbers is labelled post hoc.
