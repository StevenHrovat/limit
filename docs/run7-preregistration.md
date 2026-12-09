# Run 7 pre-registration: construct-then-verify asking (E0-ASK-2)

Written and committed **before any run 7 measurement on test data**. Date 2026-12-09 (Europe/Berlin). Design: Steven, t1226u (relayed):
"the asking mechanism should identify all the Keywords, an auto-encoded tries to match is to a constructed answer chain, and the
overlapping meta-facts are then verified". Operator meanings: `docs/asking-operators.md`, section "Run 7" (commit `5bffe74`);
`:` relates full sentences, `,` is commutative inside a sentence, `()` groups only (still undefined), `""` is the empty set.
Everything concrete below is my interpretation [I]. **No hyperparameter is tuned on any data**: every number below is fixed here.
The SciFact train split may be used only to smoke-test that the code runs; no choice is made from it.

## Method (runner `code/run7_ctv.py`, parser `code/dmp_layered/ask2.py`)
1. **Keywords.** K(q) = the distinct tokens of the question (`toks`, `[A-Za-z0-9]+`, lower case), in question order, minus the fixed
   stop-word list `docs/run7-stopwords.txt` (318 words, scikit-learn 1.9.1 `ENGLISH_STOP_WORDS`, SHA-256
   `f7f0a6c7...` of the file at commit `5bffe74`). K0(q) = the keywords that are E0 TERM labels with at least one verified unit
   (df > 0); the other keywords are the residue (right of `;`). No document-frequency cap (run 6 had df <= 0.5 N); rarity enters only
   through the idf weight in step 4.
2. **Auto-encoder -> constructed answer chain.** The encoder is the run-4 chain: a residual vector quantiser, 6 stages x 256 codes,
   fitted on the corpus document vectors (MiniLM all-MiniLM-L6-v2, normalised) with run 4's procedure (seed 0, 10 Lloyd iterations per
   stage, a sample of min(N, 100,000) documents). It is a vector-quantised auto-encoder: encode = nearest code per stage on the residual,
   decode = sum of the chosen codes. Quora reuses run 4's fitted chain (`cache/run4/rq_chain.npz`, same procedure); SciFact and
   NFCorpus are fitted here on their corpora (documents only, no queries). The keyword string " ".join(K(q)) is embedded with MiniLM and
   encoded; if K(q) is empty the whole question is embedded instead (counted). The constructed answer chain A(q) = the K0 labels (the
   E0 root an answer should hold) plus the 6 stage codes, labels `c1=<k>` ... `c6=<k>`. Document chains: each document's E0 labels
   (verified units) plus its own 6 stage codes.
3. **Candidates by chain match.** Chain score(q, d) = < decode(A(q)), decode(d) > (chain against chain, both decoded from codes).
   Candidates = the top M = 100 documents by chain score (ties by corpus order). Nothing outside the candidates is ranked.
4. **Verify the overlap and rank by it.** For each candidate d: verified labels L(d) = {w in K0(q): E0 holds a judge-verified unit
   (d, w)}; shared stages P(d) = the longest common prefix of the two code chains (0..6; stage k only counts if stages 1..k-1 agree).
   Ranking key, lexicographic: (sum over L(d) of idf(w) desc, P(d) desc, chain score desc, corpus index asc),
   idf(w) = ln(1 + (N - df + 0.5) / (df + 0.5)) with df from E0. The chain score is posed material and only breaks ties of verified
   overlap; residue words never rank.
5. **Sentences.** For each question the runner renders the text `Q? : A?` where Q = `."k1" , ."k2" ; residue words?` (or `""` when K0
   is empty) and A = `."k1" , ... , ."c1=17" , ... , ."c6=5"?`; for each of the top 10 candidates the stated overlap sentence
   `."k1" , ."c1=17"!` (`""!` when nothing is verified). All are parsed back with E0-ASK-2.

Diagnostic arms (pre-registered, reported, **no bars**): (i) chain score only (no verification); (ii) ADC: the exact keyword vector against
the decoded document chains, no verification; (iii) labels only (key without P); (iv) Dense candidates: the Dense top 100 of the whole
question with the same verification key (ties by Dense cosine); (v) Dense-K: exact MiniLM keyword vector against exact document vectors.

## Benchmarks
* **Fresh, primary: BEIR SciFact** test (300 queries, 5,183 abstracts; zip MD5 `5f7d1de60b170fc8027bb7898e2efca1`, equal to the BEIR
  README, downloaded 2026-12-09). Not used in runs 1-6. SciFact is not listed in MiniLM's model card training table (checked
  2026-12-09); the table lists S2ORC citation pairs and SPECTER triplets (scientific papers), so the domain is not wholly new to Dense.
  BM25 and Dense (MiniLM, whole question vs whole abstract, exact top 100) are computed here in the same harness (run 6's `BM25`,
  `topk_strict`, `evaluate`).
* **Secondary: BEIR Quora** test (10,000) and **NFCorpus** test (323), already seen in runs 3-6. Compared with Dense 0.8755 / 0.3167 and
  run 6 0.8686 / 0.3164 (nDCG@10, same evaluation code).
* Metrics: nDCG@10 (primary), Recall@10 and @100 (pytrec_eval, as in run 6). Each test split is run once.

## Bars
* **P1** parser: 0 violations, where a violation is a text that does not parse, does not render back to itself, or whose meaning changes
  when the `,` sides of each sentence are shuffled (seed 7). Covered: every `Q? : A?` text of every split used (SciFact test + train,
  Quora test + dev, NFCorpus test + dev) and every stated overlap sentence of the top 10 of every test question. Plus `code/tests/test_ask2.py`.
* **S1 (no harm)** SciFact test nDCG@10 of run 7 >= our BM25.
* **S2 (win)** SciFact test nDCG@10 of run 7 > our Dense.
* **Secondary (reported, labelled PASS/FAIL for clarity):** Quora > Dense 0.8755; NFCorpus > Dense 0.3167; each also against run 6.
* **Latency** (reported, no bar): per test question, median and p95 of keywords + chain encode + chain match over the corpus + verify +
  render + parse (MiniLM encoding excluded, cached), and separately MiniLM encoding of the keyword string at batch size 1.

## Predictions (written before running)
P1 passes. SciFact: S1 uncertain, S2 more likely to fail than pass (two quantisations in the chain match; ranking by verified keyword
overlap is close to coordinate matching). Quora: clearly below Dense (paraphrase questions lose meaning when stop words go, and Dense is on
home turf). NFCorpus: near our BM25, below Dense. Anything tried after seeing test numbers will be labelled post hoc.
