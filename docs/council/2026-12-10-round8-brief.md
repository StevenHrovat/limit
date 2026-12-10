You are advising on a pre-registration for a retrieval experiment (run 10 of a LIMIT-benchmark fork). Please answer in about 400 words, plain text. Do not invent references; mark anything recalled from memory as "recalled". Tag claims [checked in the file below] or [your judgement].

Context: LIMIT-small is 46 documents ("Name likes a, b, ... and z."), 1000 queries "Who likes X?". LIMIT-small-synonyms replaces every item by a synonym (done by Gemini 2.5 Pro per the paper: scientific names, similar meanings, or hypernyms if necessary; exact prompt not stated). Run 9 result: our resolver (MiniLM cosine to registry labels) gets only 27.3% of labels right at top 1; with oracle labels the store reaches R@2 0.999; the store beat plain MaxSim only on composed "X but not Y" queries. Two members disagreed on the next step: a cross-encoder resolver (Opus) vs tuned soft-negation baselines first (Neon). Steven's idea for run 10: give each label a "meaning neighbourhood" (paraphrases, synonyms, labelled near-misses) from an independent lexicon (Open English WordNet 2025), match questions against whole neighbourhoods, use a few-shot judge for borderline cases, and abstain when a question lands between neighbourhoods.

Leakage measured (OEWN vs LIMIT's own renamings, 1,066 distinct pairs): strict whole-phrase lookup links 27.4% of pairs (synonym 10.8%, direct hypernym/hyponym 12.2%, other direct 0.5%, 2-step 3.9%); relaxed head-word lookup links 38.7%; shuffled-pairs null about 0.1% (strict). OEWN has both phrases for only 36% of pairs; 76% of those are linked.

Please critique the draft below. In particular: (1) are the arms and the primary comparisons P1-P3 fair and sufficient, or is an arm missing or unfairly favoured? (2) is the U/L leakage stratification the right way to protect the interpretation? (3) are the sanity bars and stop rules achievable and honest; is anything tuned on the evaluation set by accident? (4) is the judge design (small local model, fixed thresholds 0.75/0.90, self-check 20/24) reasonable? Name concrete changes. End with a paragraph starting "Strongest objection to my own answer:" that states the best argument against what you just said.

=== DRAFT PRE-REGISTRATION ===
# Run 10 pre-registration: meaning neighbourhoods from OEWN, a few-shot judge, abstain; fresh "X but not Y" set

Written and committed **before any run 10 scoring** (no arm has been scored on any run 10 set; what exists is the leakage measure, the set builder's output,
and set-logic-only design checks listed below). Date 2026-12-10 (Europe/Berlin). Council round 8 (Moin, Claude Opus 5.5, Gemini 4 Neon; record
`docs/council/2026-12-10-round8-limit-run10-prereg.md`) criticised the plan; the choices are Moin's [I]. The idea of the neighbourhood is Steven's;
Open English WordNet was his pick (credit: `docs/OEWN-NOTICE.md`).

## Where run 9 left us (facts, run 9 data)
On LIMIT-small-synonyms (S), MaxSim and D2 both reach R@2 0.303; oracle-label D2 reaches 0.999, so the resolver is the bottleneck (top-1 label right for
27.3 % of attributes). D2 beat MaxSim only on composed "X but not Y" queries (C-not, +0.036 [0.014, 0.058]). The shuffled-label sanity bar failed as written
because it asked for a gap the arm itself could not reach (see sanity bars below: now derived from set logic). The 50k projection was cut (synonym map covers
57.2 % of item slots). Run 9's S numbers are *seen*; nothing about run 10's design was tuned on the new set below.

## How the synonyms were made (checked, not assumed)
* Paper (arXiv 2508.21038, Section 5.2, "What about non-lexical matches?"): "a version of LIMIT-small that replaces all items in the corpus with their synonyms ...
  We ask **Gemini 2.5 Pro** to come up with synonyms that don't match any other existing synonyms or original items, by using either **scientific names, similar
  meanings, or if necessary hypernyms**." Footnote 9: "it doesn't remove all lexical overlap due to items like 'Scuba Diving' -> 'Underwater Diving'".
* The exact prompt is **not stated**. `google-deepmind/limit` (checked at `90c5dd3`) contains no synonym-generation code and no synonym data; the Hugging Face card
  (`orionweller/LIMIT-small-synonyms`) says only "entities in the corpus replaced by their synonyms". WordNet is **not** mentioned as a source anywhere.
* So the renaming is LLM-generated, not WordNet-generated. It can still overlap with WordNet, because an LLM's "synonym", "scientific name" and "hypernym" lean
  on the same lexical knowledge. The next section measures how much.

## Leakage measure (computed; `code/run10_leakage.py`, `results/run10-leakage.json`, `results/run10-leakage-pairs.csv`)
Pairs: the 1,066 distinct (original item -> synonym) renamings of LIMIT-small-synonyms (1,980 item slots; no original has two synonyms; none identical;
133 pairs, 12.5 %, share a token). OEWN: 2025 edition, `english-wordnet-2025.xml.gz`, SHA-256 `9ca6d1dc...ad3fe`. A pair counts once, at its best tier.

**STRICT** (whole phrase must be in OEWN on both sides; lower-cased, simple singular forms, hyphen/space variants):
| | pairs | share of 1,066 |
|---|---|---|
| original phrase in OEWN / synonym phrase in OEWN / both | 707 / 470 / 386 | 66.3 % / 44.1 % / 36.2 % |
| **synonym** (share a synset) | 115 | 10.8 % |
| **direct hypernym/hyponym** (synonym narrower 70, broader 60) | 130 | 12.2 % |
| other direct relation (part-of 3, derivation 2, other 1; some pairs have two) | 5 | 0.5 % |
| **synonym or direct relation (headline)** | **250** | **23.5 %** |
| + within 2 hypernym steps (sibling 33, grandparent/child 11; some pairs both) | 42 | 3.9 % |
| **any link, incl. 2-step** | **292** | **27.4 %** |
| not linked | 774 | 72.6 % |

Among the 386 pairs where both phrases are in OEWN, 292 (75.6 %) are linked (250 = 64.8 % by synonym or direct relation): OEWN's *coverage* of the renaming vocabulary
is the limit, not the lexicon's willingness to link what it knows.

**RELAXED** (if a whole phrase is missing, its head word, the last token, is used; a pair whose head words are the same string is set aside as "lexical head",
because that is lexical overlap, not meaning): both sides found 800 (75.0 %); synonym 133 (12.5 %), direct hypernym/hyponym 186 (17.4 %), other direct 9 (0.8 %),
2-step 85 (8.0 %), lexical head 94 (8.8 %), not linked 559 (52.4 %). Synonym or direct relation **328 (30.8 %)**; any link **413 (38.7 %)**.

**Null:** the same measure on renamings shuffled across originals (200 shuffles, seed 10): strict about 1.1 linked pairs on average (maximum 5, about 0.1 %);
relaxed about 7.0 (maximum 15, 0.7 %). So the 23.5-38.7 % is not chance.

**How this limits the interpretation (fixed now):**
1. Any win of an OEWN-derived arm on S can come from OEWN-knowledge that Gemini's renaming already shares, not from "meaning" in general. The leakage is a **lower
   bound** (OEWN misses 64 % of renamings on at least one side; the linked share among covered pairs is 76 %).
2. Therefore the **primary claims are made only on the unlinked stratum U** (queries whose X and Y renamings are both "not linked" under the RELAXED measure;
   the part OEWN does not link), and the same arms are reported on the linked stratum L and overall as context. A gain concentrated in L is reported as
   "shared lexical resource", not as meaning.
3. LIMIT-small-synonyms is a one-pass LLM renaming with its own artefacts (scientific names, hypernyms used as synonyms); no result here is a claim about natural
   paraphrase in general. The original-corpus control (O) has no renaming, so it contains **no** OEWN leakage and tests composition and pipeline only.

## Fresh held-out "but not" set (`code/run10_make_set.py`; `data/run10-butnot/`; builder output `results/run10-butnot-build.json`)
* Pool: ordered attribute pairs (X, Y) of original LIMIT-small with exactly one document in common (so exactly one relevant document, docs(X) \ docs(Y));
  attributes containing "and"/"not" excluded; **all 1,000 run 9 C-not pairs excluded in both orders**. Pool size 84,220. Shuffle seed 10.
* `tune.jsonl`: first 300 pairs (used only to tune the soft-negation baseline); `eval.jsonl`: next 1,000 (used for nothing before scoring).
  SHA-256: tune `8f7b89e5753f8b9fcedd3a47ee30b3e5787e54a4f1fbeaf7c8578bad9831dd16`, eval `6ab0d808e7bc15f0a581f11bda50408f14fc9a1e4546ab2393b499a80d32a989`.
* Surface text alternates by index: "Who likes X but not Y?" (even) / "Who likes X and doesn't like Y?" (odd); both are parsed by one fixed regex for every arm.
* Stratum per query: U if both renamings are "not linked" (relaxed), else L. **eval: U 276, L 724; tune: U 68, L 232.** Oracle set-logic ceiling on S: 1.000.
* The same 1,000 + 300 pairs are run on the original corpus O (no renaming) as a control, and on the synonym corpus S (primary).

## Arms (resolver arms share one candidate pool; every parsed arm is given the same X and Y)
Registry = the distinct item strings of the corpus searched (as run 9; never built from LIMIT's attribute list or the queries). E0 unit = "DOC holds LABEL", verified.
**Candidate pool P(X)** for a query attribute X = the 10 registry labels with highest MiniLM cosine to "X" (all-MiniLM-L6-v2, normalised) united with the OEWN hits of X (below).

**OEWN neighbourhood of a label** (frozen function of the 2025 edition, built at ingest, never sees queries or qrels): lookup as in `code/run10_leakage.py` (RELAXED lookup).
* **core:** the label itself, its singular/plural forms, and every lemma of its synsets (synonyms/paraphrases).
* **near-miss (labelled):** lemmas of direct hypernym and hyponym synsets, and of sibling synsets (common direct hypernym). A near-miss is *not* a match.
* A query attribute X **core-hits** label L if X (forms) is in L's core, or the synsets of X and L intersect; X **near-hits** L if X is a near-miss of L.

| Arm | Resolver (X -> label or ABSTAIN) |
|---|---|
| **JN (primary)** | core hit: resolve (tie by MiniLM cosine); else few-shot judge over P(X): resolve to the label with highest p_yes if p_yes >= 0.75 (>= 0.90 for a label flagged near-miss of X); otherwise ABSTAIN |
| **J0** (ablation: no OEWN) | judge over the MiniLM top-10 only; same thresholds, no near-miss flag |
| **N0** (ablation: no judge) | core hit only; else ABSTAIN |
| **XE** (Opus's arm) | cross-encoder `cross-encoder/stsb-roberta-base` (revision `d576534b67143e2c70ee9966d7fdbf5835728d13`, Apache-2.0), score(X, label) over P(X) (MiniLM top-10 united with the same OEWN hits, for the same pool); top-1; never abstains |
| **SN** (Neon's arm) | no resolver: tuned soft negation on parsed MaxSim (below) |
| ORACLE | resolver = the published alignment map (diagnostic ceiling) |
| SHUF | ORACLE with the label -> document map permuted (seed 10; sanity) |

**Few-shot judge.** A local open model, no API: first `Qwen/Qwen2.5-1.5B-Instruct` (revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, Apache-2.0); if it fails the
judge self-check, the second and last in the ladder is `HuggingFaceTB/SmolLM2-1.7B-Instruct` (revision `31b70e2e869a7173562077fd711b654946d38674`, Apache-2.0); if that fails
too, the judge arms (JN, J0) are reported as "judge failed its self-check" and stop there. CPU, fp32/bf16 as fits, greedy, no sampling. Prompt (chat format, system line
"Answer with Yes or No."): the question "Do A and B name the same thing, or nearly the same thing (a synonym, a scientific name, a translation, a paraphrase)?" followed
by the 8 hand-written few-shot items of `data/run10-judge-items.json` (SHA-256 `bce61f7d...b9816`; 4 Yes, 4 No; none from LIMIT or from OEWN lookups; checked by
`code/run10_check_judge_items.py`), then the pair (A = the query attribute X, B = the label). **p_yes** = softmax over the next-token logits of "Yes" and "No".
Thresholds 0.75 / 0.90 are fixed here and are **not tuned** on any data.
**Judge self-check (before any arm is scored):** the 24 other hand-written pairs of the same file (12 Yes, 12 No, including broader/narrower/sibling near-misses);
a pair counts as correct only if p_yes >= 0.75 for Yes items or p_yes <= 0.25 for No items (abstain-zone = wrong). Pass: at least 20 of 24.

**Ranking after resolution** (all resolver arms and ORACLE/SHUF): both X and Y resolved: H = docs(L_X) \ docs(L_Y) first; only X resolved: docs(L_X) first; otherwise
(X not resolved) no hard set. Everything else, and the order inside every group, is by the SN score (so abstaining can never rank below the tuned baseline,
only wrong resolution can). Ties by corpus order.

**SN, tuned soft negation (frozen on `tune.jsonl`, S corpus, R@1).** m(.) = MaxSim-MiniLM of "Who likes P?" over the document's items (as run 9).
Two families compete: **linear** score = m(X) - lambda * m(Y), lambda in {0, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3}; **gate** documents with m(Y) >= tau move below all others,
ordered by m(X), tau in {0.30, 0.35, ..., 0.90}. The single best setting on `tune.jsonl` (ties: smaller lambda, larger tau, linear before gate) is frozen and used for
SN and as the fallback order of every other arm. The untuned run 9 rule (lambda = 1) is also reported. Tuning only on the S tune set is *favourable* to SN; that is intended.

## Metrics and statistics
* **Primary: R@1** (one relevant document per query). Also MRR, R@2.
* Resolver diagnostics on parts (X and Y separately): coverage (not abstained), accuracy over all, selective accuracy among resolved (Wilson 95 % interval).
* Intervals: paired bootstrap over queries, 10,000 resamples, seed 10. Primary comparisons use **98.3 % intervals** (three comparisons, Bonferroni); everything else 95 %.
* "A beats B" = A's point estimate higher AND the paired interval of A - B excludes 0. "Tie" = the whole interval lies within +/-0.03. Otherwise "not shown".

## Primary comparisons (S corpus, `eval.jsonl`, **U stratum, n = 276**; L stratum and all 1,000 reported alongside, not as claims)
* **P1** JN beats SN. * **P2** JN beats XE. * **P3** JN beats J0 (what OEWN adds beyond the same judge).
Reading: P1 and P2 true -> "the resolver-and-store design beats the tuned baseline and the cross-encoder resolver on unleaked renamings"; P1 false -> tuned soft negation
is enough and the run 9 C-not gain was a weak-baseline artefact; P3 false -> OEWN adds nothing beyond the judge. ORACLE vs SN is reported as the ceiling the store gives with a perfect resolver.
Secondary (seen data, labelled): resolver top-1 accuracy and R@2 on the 1,000 single-attribute S queries per arm.

## Sanity bars (all derived from set logic or arithmetic, not from an arm's score)
* **Z1 judge self-check** >= 20/24 (above).
* **Z2 oracle ceiling:** ORACLE R@1 on S eval >= 0.99 (builder: ceiling 1.000).
* **Z3 pipeline on O:** on the original corpus, for each resolver arm, resolver accuracy on the X part >= 0.95 (the label is in the registry verbatim) and an exact-string resolver R@1 >= 0.99.
* **Z4 shuffled:** SHUF R@1 <= 0.06 (design-time set-logic simulation over 20 permutations: mean 0.022, max 0.029, no encoder, no arm).
An arm that violates a bar for its own pipeline (Z1 for JN/J0, Z3 for any resolver arm) is reported as "defective", not as a result.

## Stop rules
1. Order: judge self-check -> SN tuning on `tune.jsonl` -> each arm once on eval S and eval O -> report. No arm is run twice; a crash may be re-run with identical settings and is logged.
2. The first violated sanity bar stops the arms that depend on it; nothing is "fixed" and re-run. A change is an amendment committed before the next scoring, and that run is labelled exploratory.
3. Compute: after the judge's per-call time is measured on the self-check, if the projected total judge time exceeds 8 hours on this box, stop and report; no shrinking of the pool.
4. Nothing is chosen on `eval.jsonl`. Anything beyond this file is post hoc and labelled so.
5. This run ends the LIMIT experiments for now: no run 11 and no paper claim before Steven has read the result. A fresh "but not" set, if ever needed, uses seed 12 (reserved).
6. Negative results are reported with the same weight and the same detail.

## Predictions (before running)
* The judge self-check passes with the 1.5B model: 50/50. JN resolves more labels than run 9's cosine top-1 (27.3 %) but far fewer than ORACLE; core hits cover mainly the L stratum.
* SN-tuned beats the untuned rule and narrows the run 9 C-not gap; P1 is more likely false than true on U (U has the fewest OEWN hits; the judge alone is weak). P2: coin flip.
* P3 true on all queries (OEWN hits are the confident part) but not on U.
