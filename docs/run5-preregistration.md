# Run 5 pre-registration: the contrastive chain (Q5) and a fallback fix

Written and committed **before any run 5 measurement** (only the data download and an ID check were done). Date 2026-12-09 (Europe/Berlin).
Steer: Steven pt1215u / pt1216u ("a chain-like auto encoder"; "If the encoder auto-shrinks it to the shortest chain possible while encoding,
the resulting chains should be optimal, right?"). Concrete design = my interpretation [I]. Run 4 pre-registered this as run 5.

## Data and leak filter
* Training pairs: the original Quora question-pairs release, `quora_duplicate_questions.tsv` (http://qim.fs.quoracdn.net/, 58,176,133 bytes,
  MD5 b6d5672bd9dc1e66ab2bb020ebeafb8d; 404,290 pairs, 149,263 duplicates; "subject to our Terms of Service, allowing for non-commercial use").
  Not committed (in `cache/run5/`).
* Checked before writing this: BEIR Quora IDs are the release's `qid`s (2,000 of 2,000 test query IDs and 4,997 of the first 5,000 corpus IDs
  carry the same text).
* **Filter:** forbidden = every BEIR test and dev query ID and every document ID in the test and dev qrels; also their texts
  (lower-cased, whitespace-normalised). A pair is dropped if either question's ID or normalised text is forbidden. Counts are reported.
  Bar **C1**: after filtering, 0 training questions (by ID or normalised text) are a test/dev query or a test/dev relevant document.

## Model (modest; fixed before running)
* Contrastive adapter on top of the frozen MiniLM vectors (the ones already cached for the corpus; training questions not in the corpus are
  encoded with the same model): a linear map W (384 x 384, initialised to the identity) followed by L2 normalisation, trained with InfoNCE
  (temperature 0.05, in-batch negatives, plus the non-duplicate partner of each question as an extra hard negative where the training set has one),
  batch 512, AdamW lr 1e-3, 3 epochs, seed 0, CPU. Hyper-parameters are fixed here, not tuned.
* The chain: the same residual quantiser as run 4 Q5 (6 stages x 256 centroids, k-means 10 iterations, seed 0, 100,000 corpus vectors), fitted on
  the **trained** corpus vectors. "Contrastive" applies to the space the chain quantises; the stages themselves are k-means, not trained end to end.
* Adaptive stop rule kept: a query's chain stops at the first length where one more stage no longer changes its nearest E0 document (in the trained space).

## Arms (BEIR Quora test, 10,000 queries, run once; tuning on dev only)
| Arm | What |
|---|---|
| Dense | MiniLM single vector (run 3: 0.875) |
| Dense-T | the trained single vector (diagnostic: does training help the encoder) |
| Q5T | run 4's Q5 rule with the trained chain (prefix match + E0 term check, resolved first ordered by the numeric spokes, else Q3) |
| Q4T | run 4's Q4 door with the trained vectors (tau tuned on dev from the same grid), fallback Q3 |
| Q6 | run 4's Q4 door (MiniLM, tau 0.88 from run 4), **fallback = the door's own ranking (Dense)** instead of Q3 |
| **Q6T (primary)** | Q4T's door, **fallback = Dense-T ranking** |
Honest note, stated now: in Q6 the fallback quarter **is** Dense by construction, and in Q6T it is Dense-T; these variants can only differ from the
plain embedding on the resolved queries (where verified matches are put first, ordered by the numeric spokes).

## Bars
* **C1** leak filter clean (above).
* **C2** prefix sharing on held-out pairs (the 15,675 test qrels pairs) after training beats run 4 (0.788 / 0.502 / 0.296 for 1 / 2 / 3 stages)
  by at least +0.05 at 2 stages; random-pair sharing reported alongside.
* **C3** Q5T nDCG@10 > run 4's Q5 (0.698).
* **C4** Q6 nDCG@10 >= Dense (0.875) (the fallback fix closes the gap).
* **C5 (the real win)** Q6T nDCG@10 > Dense 0.875.
* Also reported: average chain length; nDCG@10 of every arm against Dense; resolved shares; dev results.
* Predictions: C1 and C2 pass; C3 passes but Q5T stays well below Dense; C4 roughly equal to Dense (within 0.005); C5 is decided mostly by
  whether Dense-T beats Dense, since fine-tuning on Quora pairs usually helps on Quora.

## Resumability
Stages write to `cache/run5/` and are skipped if their file exists; logs in `logs/`.
