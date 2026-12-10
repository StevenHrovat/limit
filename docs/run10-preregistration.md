# Run 10 pre-registration: meaning neighbourhoods from OEWN, a few-shot judge, abstain; fresh "X but not Y" set

Written and committed **before any run 10 scoring** (v1 committed first as `738a2e6`; this is v2, revised once after the council critique, see the amendment log at the end) (no arm has been scored on any run 10 set; what exists is the leakage measure, the set builder's output,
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
3. **U is almost entirely "OEWN is blind"** (builder result, below: of 276 eval queries in U only 10 have all four phrases found in OEWN, 266 have a phrase OEWN lacks).
   So on U an OEWN neighbourhood can seldom help by construction; on L it helps exactly where its knowledge overlaps with the renaming. **This experiment therefore cannot
   separate "OEWN knowledge" from "knowledge Gemini and OEWN share"**: P3 measures whether OEWN helps *on LIMIT's renaming*, not meaning in general. Cleanly separating the two
   needs renamings made by a process independent of both (human or a different method); that is an open step, not part of run 10.
4. The OEWN lookup rules (forms, head-word fallback, tier definitions) were developed while looking at all 1,066 renamings, which include the pairs of the eval set. No arm score was
   involved, but it is a design leak and is declared. The judge items were written after I had seen run 9's S data (including the two example renamings on the card).
5. By design the judge and the near-miss flag reject hypernym/hyponym renamings, while LIMIT's own renaming uses hypernyms "if necessary" (12.2 % direct hypernym/hyponym pairs, strict).
   Those pairs are in L (linked), so U is unaffected, but JN is expected to lose them on L.
6. LIMIT-small-synonyms is a one-pass LLM renaming with its own artefacts (scientific names, hypernyms used as synonyms); no result here is a claim about natural
   paraphrase in general. The original-corpus control (O) has no renaming, so it contains **no** OEWN leakage and tests composition and pipeline only.

## Fresh held-out "but not" set (`code/run10_make_set.py`; `data/run10-butnot/`; builder output `results/run10-butnot-build.json`)
* Pool: ordered attribute pairs (X, Y) of original LIMIT-small with exactly one document in common (so exactly one relevant document, docs(X) \ docs(Y));
  attributes containing "and"/"not" excluded; **all 1,000 run 9 C-not pairs excluded in both orders**. Pool size 84,220. Shuffle seed 10.
* `tune.jsonl`: first 300 pairs (used only to tune the soft-negation baseline); `eval.jsonl`: next 1,000 (used for nothing before scoring).
  SHA-256: tune `3753808eebf1381611867e639fc3b443b609bfcba32c4a6c34d8b00faf190e33`, eval `d76760663786d44ffdf4d12298fbd3279076b46bd95eed484dd9dd821ec3bc4c`.
* Surface text alternates by index: "Who likes X but not Y?" (even) / "Who likes X and doesn't like Y?" (odd); both are parsed by one fixed regex for every arm.
* Stratum per query: U if both renamings are "not linked" (relaxed), else L. **eval: U 276, L 724; tune: U 68, L 232.** U splits into **Uc** (all four phrases found in OEWN by the strict lookup,
  so "unlinked" is a finding; eval 10, tune 3) and **Um** (OEWN lacks a phrase; eval 266, tune 65). Oracle set-logic ceiling on S: 1.000. (Builder v2: the `substratum` field was added after the
  council critique; the first build's pairs and order are unchanged, only the file hashes differ.)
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
| **XE** (Opus's arm, forced) | cross-encoder `cross-encoder/stsb-roberta-base` (revision `d576534b67143e2c70ee9966d7fdbf5835728d13`, Apache-2.0), score(X, label) over the same pool P(X); top-1; never abstains |
| **XE-abs** | as XE, but ABSTAIN if the top score < 0.75 (a fixed, untuned "same meaning" level, parallel to the judge's 0.75; no tuning on any data) |
| **JN-f** (forced) | as JN, but when the judge would abstain, take the pool label with the highest p_yes (never abstains); the like-for-like partner of XE |
| **SN** (Neon's arm) | no resolver: tuned soft negation on parsed MaxSim (below) |
| ORACLE | resolver = the published alignment map (diagnostic ceiling) |
| SHUF | ORACLE with the label -> document map permuted (seed 10; sanity) |

**Few-shot judge.** A local open model, no API: first `Qwen/Qwen2.5-1.5B-Instruct` (revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, Apache-2.0); if it fails the
judge self-check, the second and last in the ladder is `HuggingFaceTB/SmolLM2-1.7B-Instruct` (revision `31b70e2e869a7173562077fd711b654946d38674`, Apache-2.0); if that fails
too, the judge arms (JN, J0) are reported as "judge failed its self-check" and stop there. CPU, fp32/bf16 as fits, greedy, no sampling. Prompt (chat format, system line
"Answer with Yes or No."): the question "Do A and B name the same thing, or nearly the same thing (a synonym, a scientific name, a translation, a paraphrase)?" followed
by the 8 hand-written few-shot items of `data/run10-judge-items.json` (SHA-256 `bce61f7d...b9816`; 4 Yes, 4 No; none from LIMIT or from OEWN lookups; checked by
`code/run10_check_judge_items.py`), then the pair (A = the query attribute X, B = the label). **p_yes** = softmax over the next-token logits of "Yes" and "No".
Thresholds 0.75 / 0.90 are fixed here and are **not tuned** on any data. p_yes uses the next-token logits of the first token of "Yes" and "No" as the model's tokenizer produces them at the start of the assistant answer
(no leading space; the token ids are logged). One direction only (A = query attribute, B = label); the reverse direction is not averaged (a limit, not done for cost). Equal p_yes: tie by MiniLM cosine, then registry order.
Judge calls are cached by distinct (attribute, label) pair and the few-shot prefix is computed once; J0's pool is a subset of JN's and shares the cache.
**Judge self-check (before any arm is scored):** the 24 other hand-written pairs of the same file (12 Yes, 12 No, including broader/narrower/sibling near-misses);
a pair counts as correct only if p_yes >= 0.75 for Yes items or p_yes <= 0.25 for No items (abstain-zone = wrong). Pass: at least 20 of 24; the score is reported with its Wilson 95 % interval
(20/24 has a lower bound of about 0.64, which is a weak guarantee; stated, not hidden). The judge's p_yes distribution on `tune.jsonl` candidates is reported as a diagnostic only, never used to set a threshold.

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
* Intervals: paired bootstrap over queries, 10,000 resamples, seed 10. Primary comparisons (four) use **98.75 % intervals** (Bonferroni); everything else 95 %.
  Sensitivity, reported with every primary comparison: a **cluster bootstrap by relevant document** (46 clusters), because queries share attributes and documents. A "beats" that holds only at query level is worded "beats at query level only".
* "A beats B" = A's point estimate higher AND the paired query-level interval of A - B excludes 0. "Tie" = the whole interval lies within +/-0.03. Otherwise "not shown".
* **Power, stated now:** with n = 276 (U) and about 20 % of queries differing between two arms, a 98.75 % interval is about +/-0.07 wide each side, so the smallest detectable difference on U is about 0.07
  and a "tie" by the +/-0.03 rule is practically impossible on U; on U the verdicts are only "beats" or "not shown". On all 1,000 queries the half-width is about +/-0.04.

## Primary comparisons (S corpus, `eval.jsonl`)
* **P1** JN beats SN, on **U** (n = 276).
* **P2a** JN beats XE-abs, on **U**. **P2b** JN-f beats XE, on **U**. (Like for like: both abstaining, both forced.)
* **P3** JN beats J0, on **all 1,000** queries (what OEWN adds beyond the same judge; this includes the leaked stratum L, so a positive P3 means "OEWN helps on LIMIT's renaming", see point 3 above; on U, P3 is reported as a safety check that OEWN does not hurt).
L stratum, Uc/Um and all queries are reported alongside for every comparison, not as claims.
Reading: P1 true -> "the resolver-and-store design beats the tuned baseline on renamings OEWN does not link"; P1 false -> tuned soft negation is enough and the run 9 C-not gain was a weak-baseline artefact;
P2a/P2b -> which resolver (judge or cross-encoder) is better with and without the right to abstain; P3 false -> OEWN adds nothing beyond the judge. ORACLE vs SN is reported as the ceiling the store gives with a perfect resolver.
Secondary (seen data, labelled): resolver top-1 accuracy and R@2 on the 1,000 single-attribute S queries per arm.

## Sanity bars (all derived from set logic or arithmetic, not from an arm's score)
* **Z1 judge self-check** >= 20/24 (above).
* **Z2 oracle ceiling:** ORACLE R@1 on S eval >= 0.99 (builder: ceiling 1.000).
* **Z3 pipeline on O:** on the original corpus, for each resolver arm, resolver accuracy on the X part >= 0.95 (the label is in the registry verbatim) and an exact-string resolver R@1 >= 0.99. (For JN this is nearly trivial, a verbatim label is a core hit; it really tests J0, XE, XE-abs.)
* **Z4a shuffled, pipeline (set logic only):** with labels permuted and a *random* fallback order, R@1 <= 0.06 (design-time simulation over 20 permutations: mean 0.022, max 0.029; no encoder, no arm). This checks the ranking code, not an arm.
* **Z4b shuffled, with the real fallback:** SHUF (permuted map, SN fallback order) must have R@1 below SN's, paired 95 % interval of SN - SHUF excluding 0. This is reported, not a defect trigger: if it fails the store is not doing the work, which is a finding.
  (My first draft had used Z4a with the SN fallback silently omitted, which Neon caught: SN's order carries signal, so Z4a alone is not the bar for the real SHUF arm.)
An arm that violates a bar for its own pipeline (Z1 for JN/J0, Z3 for any resolver arm) is reported as "defective", not as a result.

## Stop rules
1. Order: judge self-check -> SN tuning on `tune.jsonl` -> each arm once on eval S and eval O -> report. No arm is run twice; a crash may be re-run with identical settings and is logged.
2. The first violated sanity bar stops the arms that depend on it; nothing is "fixed" and re-run. A change is an amendment committed before the next scoring, and that run is labelled exploratory.
3. Compute: judge calls are cached by distinct (attribute, label); the eval and tune sets draw on one vocabulary of about 1,000 attributes, so at most about 1,000 x (10 + OEWN hits) calls for S, fewer for O.
   After the per-call time is measured on the self-check, projected total = unique calls x mean seconds per call; if that exceeds 8 hours on this box, stop and report; no shrinking of the pool.
4. Nothing is chosen on `eval.jsonl`. Anything beyond this file is post hoc and labelled so.
5. This run ends the LIMIT experiments for now: no run 11 and no paper claim before Steven has read the result. A fresh "but not" set, if ever needed, uses seed 12 (reserved).
6. Negative results are reported with the same weight and the same detail.

## Predictions (before running)
* The judge self-check passes with the 1.5B model: 50/50. JN resolves more labels than run 9's cosine top-1 (27.3 %) but far fewer than ORACLE; core hits cover mainly the L stratum.
* The Uc substratum (10 queries) is too small to say anything; Um dominates U, so on U OEWN will mostly be silent and JN ~ J0.
* SN-tuned beats the untuned rule and narrows the run 9 C-not gap; P1 is more likely false than true on U (U has the fewest OEWN hits; the judge alone is weak). P2: coin flip.
* P3 true on all queries (OEWN hits are the confident part) but not on U.

## Amendment log
* v1 (`738a2e6`): first draft, committed before the council critique and before any scoring.
* v2 (this commit): after the council critique (record in `docs/council/2026-12-10-round8-limit-run10-prereg.md`). Changed: XE-abs and JN-f added (both members: XE was handicapped by never abstaining);
  P3 moved from U to all queries (U is almost entirely OEWN-blind, both members); P2 split into P2a/P2b; Bonferroni over four; Uc/Um sub-strata added and the build's hashes updated (no pair changed);
  cluster-bootstrap sensitivity; power statement; Z4 split into Z4a/Z4b (Neon: SN fallback was omitted); judge ties, token ids, Wilson interval, caching and the compute formula; declared design leak and hypernym mismatch.
  **Not adopted:** tuning abstain thresholds for XE or the judge on `tune.jsonl` (each member warned against it in its own objection; shared items with eval, 68 U queries; XE-abs uses a fixed 0.75);
  averaging both judge directions (cost); a larger eval set (needs the reserved seed 12, not spent).
