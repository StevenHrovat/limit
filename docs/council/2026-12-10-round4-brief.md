# Council round 4 brief: pushing the LIMIT fork (2026-12-10)

You are a member of a small proof-approach discussion group (Moin = convener/scribe, Claude Opus 5.5, Gemini 4 Neon). Advisors only:
counsel, not action. Seats are lenses, not limits: answer the WHOLE brief. Invent nothing; if you are unsure of a fact, say so.
No tools are needed; everything you need is below. If the question is wrong, say so.

## The ask (Steven Hrovat, quoted)
"use your combined understanding to really push the limit fork, like I hope it can be :)"

## Background
Weller, Boratko, Naim, Lee (arXiv 2508.21038), "On the Theoretical Limitations of Embedding-Based Retrieval": with one d-dim vector per
query and per document, the number of top-k document sets that some query can return is bounded by d (margin / sign-rank argument).
LIMIT: 50,000 docs "<Name> likes a, b, ..., and z." (45 items each), 1,000 queries "Who likes X?", 2 relevant docs per query;
LIMIT-small keeps only the 46 relevant docs. Paper Table 5 (full LIMIT R@2/10/100): BM25 85.7/90.4/93.6; GTE-ModernColBERT 23.1/34.6/54.8;
single vectors far lower. Paper section 5.3: a synonym version of LIMIT-small on which BM25 "drops more than 89%".

Our fork StevenHrovat/limit (branch dmp-layered) tests a "DMP-native" design: a root meaning space E0 of judge-checked claims with shared
ID labels (a label registry + a controlled-English grammar "DOC likes ATTR." / "Who likes ATTR?" + a store of verified claim units),
with "hyper-layers" (numeric spokes) attached in parallel to the hub. Every run was pre-registered: rule and arms committed before any
test measurement; post hoc results are labelled.

## What each run showed (from DMP_REPORT.md; our numbers)
* Run 1 (chained layers, LIMIT full): a single-vector door first (512 reals, 1,000 candidates) caps recall: R@2/10/100 0.828/0.840/0.840,
  below our BM25 0.928/0.946/0.965. A lexical "vBox identity check" alone (one clause holds every query content token) gives 0.997/1.000/1.000.
  Clause multi-vector MaxSim (MiniLM-L6 + PCA, r=64, 2,819 floats/doc) 0.961/0.967/0.970 vs ColBERT-small-96 (11,224 floats/doc) 0.750/0.901/0.950.
  Dense MiniLM single vector 0.001/0.006/0.029.
* Run 2 (vETM, parallel spokes, pre-registered): A1 "E0-constructive" (exact registry IDs) 1.000/1.000/1.000 on LIMIT full and small;
  numeric hub A2 0.996/0.998/0.998. The report itself says: "A1's 1.000 is exact structure, not meaning ... It would give about 0 on
  paraphrases and new words (OPEN by design)." Stress test only with rule-made aliases (lower-case, plural s): A1 0.995, BM25 0.549.
* Runs 3-6 (BEIR Quora, natural reworded questions, nDCG@10): no DMP arm beat Dense MiniLM 0.875 (run 3 vETM 0.838; run 4 door 0.863;
  run 5 trained door 0.864; run 6 asking 0.869). NFCorpus run 6: 0.316 vs Dense 0.317 (post hoc 0.320, not a bar). E0 "resolved" only
  16.75% of Quora queries and on those made results worse. Caveat: MiniLM's training mix includes Quora duplicates.
* Run 7 (construct-then-verify, SciFact fresh): 0.532 vs BM25 0.659 and Dense 0.645: fail. A pre-registered diagnostic, "Dense top-100 +
  the same verified-overlap check", gave 0.657.
* Run 8 (answer-first ingest records, FiQA + ArguAna): both pre-registered wins over Dense passed: FiQA 0.411 vs 0.369, ArguAna 0.519 vs
  0.504. But a query-time word-set check alone gives 0.416 / 0.509, and a post hoc Dense+BM25 mix 0.413 / 0.512. Verdict in the report:
  "checking Dense's candidates against stored facts clearly helps; answer-first storage adds a small, set-dependent extra; 'answer-first
  beats a standard hybrid' is not shown". All gains are reordering inside Dense's top 100.
* Known gaps: our BM25 is below BEIR's published numbers on Quora and NFCorpus (cause unknown); one encoder (MiniLM-L6) throughout;
  Steven's terms vII, MW transcoder, GG channel are interpreted by us, not defined in his repos.

## The open step, and a new fact
The report's open step O1 ("decisive test"): the paper's synonym LIMIT-small, then believed unavailable. Today a web search found it public:
Hugging Face `orionweller/LIMIT-small-synonyms` (cc-by-4.0). Its card: "same structure as LIMIT-small, but with entities in the corpus
replaced by their synonyms. The queries remain exactly the same" (e.g. "Quokkas" -> "Short-tailed wallabies", "Chess" -> "Chaturanga").
46 docs, 1,000 queries, 2,000 qrels. No retrieval number has been measured on it by us. The box is CPU-only (8 cores, 15 GB RAM, ~36 GB disk),
MiniLM-L6 is cached; smaller open encoders can be downloaded.

## Questions (answer all; be concrete; ~600 words max)
(a) The strongest next experiment that could show the approach is really beyond the embedding limit (not an artifact of LIMIT's construction),
    including the natural-paraphrase test. Name arms, controls, the primary bar, and what result would count as failure.
(b) Threats to validity in the existing results.
(c) What would make it convincing to outside IR researchers.
(d) End with the strongest objection to your own answer.
Start your answer with ONE line of at most 25 words that sums up your position (it will be quoted verbatim).
