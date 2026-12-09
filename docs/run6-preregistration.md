# Run 6 pre-registration: the asking mechanism in D6 operators

Written and committed **before any run 6 measurement**. Date 2026-12-09 (Europe/Berlin). Steer: Steven t1218u / t1220u (relayed).
Operator meanings and their narrowest use: `docs/asking-operators.md` (commit `b9e43df`); `,` and `()` are **[undefined]** in D6, so `,` is
outside the grammar and `()` only groups; there is no alternative (OR). Everything concrete below is my interpretation [I].

## The mechanism (code: `code/dmp_layered/ask.py`, runner `code/run6_ask.py`)
* **Parser** (E0-ASK-1, grammar in `docs/asking-operators.md`): an asking sentence -> a typed query {hard labels, soft labels, residue}.
  Labels must be exact registry labels (unknown label -> OPEN). Round trip: render(parse(s)) = s.
* **Rewriter** (free text -> asking sentence):
  * Quora / NFCorpus: the question's distinct tokens (`[a-z0-9]+`, lower case) with document frequency <= 0.5 N that are **exact** E0 TERM labels
    are *named*; all other tokens are the residue (`;` side). The run-4 door decides which named words are hard: if the nearest E0 document
    by MiniLM cosine has cosine >= tau, every named word with a verified unit in that document becomes `."w"!`, the other named words stay
    posed `."w"`; below tau all named words stay posed.
  * LIMIT: the run-2 compiler's exact label lookup (`parse_sentence`, label only); the attribute becomes `."<label>"!`, the rest
    ("who likes") is the residue.
* **Execution**, exact first: H = the documents holding verified units for **all** hard labels (exact lookup in the root). If there is no hard
  label, or H is empty, the query is OPEN and falls back: Quora / NFCorpus -> the door's own ranking (Dense); LIMIT -> nothing.
  If H is non-empty: H first, ordered by the number of posed labels each document satisfies, then by the fuzzy score; then the
  fallback ranking for the rest. Fuzzy score (Quora / NFCorpus): **primary** = MiniLM cosine of the whole question (the door's embedding;
  a deviation from "fuzzy only for the residue", stated here); **ablation** = MiniLM cosine of the residue words alone. LIMIT: corpus order (as A1).
* **Tie-break.** A tie = the top group of H with the same posed count and more than one document. The best-splitting attribute = the E0 TERM
  (not in the question) whose presence in the tied group is closest to half. Reported, gold-free: tie rate, mean group size, the share of ties
  where that one attribute leaves at most one document on each side ("one extra attribute resolves it"). **Oracle arm (labelled, separate,
  not a main score):** the question is asked and answered from the gold (does the first relevant document of the group have the attribute?),
  the other side is dropped once; its nDCG@10 and the share where the kept side has one document are reported.
* tau: Quora and NFCorpus, chosen on their **dev** split from {0.30, 0.32, ..., 0.98} by nDCG@10 of the primary arm; the test split runs once.

## Benchmarks
* **(a) LIMIT** (full, 50,000 docs, 1,000 queries; E0-LIMIT-1 registry). Compared with run 2 A1 (Recall@2/10/100 = 1.000/1.000/1.000)
  and BM25 (0.928/0.946/0.965, run 2 re-run).
* **(b) BEIR Quora** test (10,000 queries) as in runs 3 to 5; compared with Dense 0.875 and the run-4 door 0.863. MiniLM's model card lists
  "Quora Question Triplets" (103,663 tuples) in its training mix: home turf for Dense.
* **(c) BEIR NFCorpus** (3,633 documents, 323 test queries, graded qrels; download 2,448,432 bytes, MD5 a89dba18a62ef92f7d323ec890a0d38d = BEIR
  README). Why: medical topic queries over PubMed abstracts, attribute-heavy (named nutrients, diseases); **not listed** in MiniLM's training
  table (checked 2026-12-09; the table does list S2ORC scientific abstracts, so the domain is not wholly new). Licence: not reported (BEIR
  Appendix E lists NFCorpus among four datasets without a reported licence); used for non-commercial research, not committed. Published BM25
  nDCG@10 0.325 (BEIR Table 2). Our BM25 and Dense run in the same harness.
* Metrics: nDCG@10, Recall@2/10/100 (pytrec_eval; BEIR's identical-ID rule); latency per query (median, p95) of rewrite + parse + execute.

## Bars
* **P1** parser: 0 round-trip violations over every rewritten question of the three benchmarks (test and dev), and the unit tests (`,` -> OPEN,
  `""` rejected, unknown label -> OPEN, `()` changes nothing).
* **L1** LIMIT: asking Recall@2/10/100 = 1.000 / 1.000 / 1.000 (equal to A1) and above BM25.
* **K1** Quora: asking nDCG@10 >= 0.863 (run-4 door). **K2 (win)** Quora: asking nDCG@10 > 0.875 (Dense).
* **N1** NFCorpus: asking nDCG@10 >= our BM25. **N2 (win)** NFCorpus: asking nDCG@10 > our Dense.
* Predictions: P1, L1 pass; K1 passes narrowly or ties, K2 fails; on NFCorpus the hard intersection is often empty (long questions vs abstracts)
  so asking is close to Dense; N2 uncertain.
