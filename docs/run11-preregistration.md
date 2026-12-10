# Run 11 pre-registration: the rotation-vII method (complex steps along the OEWN hierarchy, "not" as a direct link)

Written and committed **before any run 11 scoring** (v1; see the amendment log at the end). Date 2026-12-10 (Europe/Berlin). Written by Moin.
Tags: **[S]** Steven's words or decisions, quoted; **[I]** Moin's choices. No run 11 arm has been scored on any set. What has been run before this file:
synthetic self-tests of the runner and one timing call on `tune.jsonl` that read no relevance and computed no metric.

Run 10's stop rule 5 said "no run 11 ... before Steven has read the result". Steven has read run 10's judge-free result (he commented on the weak recall, 2026-12-10) and asked
for this run; that is why it exists.

## 1. What is being tested
Steven's core mechanism **[S]** (standing rule): a meaning step is the complex multiplication by `r·e^{iφ}`; the rotation carries the phase toward the next label with no loss
(transport), and `r < 1` shrinks the modulus (decay); both hold together at every step. His vII definition **[S]** (`docs/vII-definition-v1.md`): "The phase is ultimately
linked to one Label, which may be filled with anything a vBox can be. The meaning step is the hierarchical order, related to the meaning-net of the query, by which the
chain/route from input form to output meaning+identity can be constructed." Confirmed reading: each step rotates toward the next label and the modulus shrinks a little;
a synonym is the same label at nearly full modulus; a hypernym hop arrives with a smaller modulus; the step order comes from the OEWN hierarchy.
P6 **[S]**, 2026-12-10: "not" is a direct link that hooks straight onto the label it excludes, as its own step in the chain ("Yes! We try to map every meaning, not is an important part of that.").

Run 11 asks: on LIMIT-small-synonyms (S), does a retrieval arm built **only** from this mechanism (routes of complex steps over OEWN 2025, scored by their modulus, the
label read from the phase) beat the tuned baseline SN and the OEWN core-hit arm N0 of run 10, on the same frozen "X but not Y" sets? Every other choice below is **[I]**.

## 2. Data (unchanged from run 10; hashes in `docs/run10-preregistration.md`)
* `data/run10-butnot/tune.jsonl` (300; U 68, L 232) and `eval.jsonl` (1,000; U 276, L 724; Uc 10, Um 266). One relevant document per query. Surface forms "Who likes X but not Y?" and
  "Who likes X and doesn't like Y?", parsed by run 10's fixed regex.
* Corpora: S (synonym corpus, primary) and O (original, control). Registry = distinct item strings of the corpus searched (S: 1,068 labels), never built from queries or qrels.
* OEWN 2025 (`english-wordnet-2025.xml.gz`, fetched by `code/run10_fetch_oewn.py`; CC BY 4.0, credit in `docs/OEWN-NOTICE.md`), with run 10's lookup (`code/run10_leakage.py`: forms, RELAXED head-word fallback).

## 3. The method, rotation-vII (RV) [I, built on S]
**Nodes and phases (P3).** Registry label k of K has phase `φ = 2πk/K`; the input form (the query phrase) has phase 0; each OEWN synset has a fixed phase from a hash of its id.
**Steps (P1).** A step from node a to node b multiplies by `r·e^{i(φ_b − φ_a)}`. Step types and moduli:
| step | when | modulus |
|---|---|---|
| lookup | the whole phrase is an OEWN lemma (run 10 forms) | 1 (not a meaning step, not counted) |
| head | the phrase is not in OEWN; its head word (last token) is (modifier dropped) | `r_head` |
| synonym | the query side and the label side share a synset, different strings | `r_syn` |
| hypernym / hyponym hop | one edge of OEWN's hypernym or instance-hypernym relation | `r_hyp` each |
| identity | the normalised forms of phrase and label are equal | empty route, |z| = 1 |
**Routes (P4, the hierarchical order).** From the query phrase's synsets **up** a hypernyms, then **down** b hyponyms to a label's synsets (a tree path through a common ancestor),
`a + b ≤ D`. For each (phrase, label) the route with the largest modulus is kept (ties: fewer steps). The product telescopes: **the phase of a route equals the phase of its target
label exactly (transport), its modulus is the product of the step moduli (decay)**, the algebra proved in gravity PR #101. The runner multiplies the complex steps explicitly and
**reads the label back from the phase** (nearest of the K label phases); the modulus used for scoring is the exact product.
**Count.** The integer count of a route = number of meaning steps (head + synonym + hops). Reported as a diagnostic only.
**Meaning net of the query (P5).** The OEWN neighbourhood of each phrase up to D hops, built at query time from the phrase alone (no qrels, no other query).
**Abstain (P9).** Routes with modulus `< θ` are dropped. A phrase with no remaining route abstains.
**"But not" (P6, [S] decision, [I] numbers).** The Y phrase gets its own routes; the not-step hooks straight onto each label Y reaches, **with no rotation** (it stays the excluded
label), tag "not", modulus `r_not < 1`. Its amplitude is `r_not · |z_Y|`.
**Document score.** `A_X(d)` = largest modulus of an X route whose (phase-decoded) label d holds; `N_Y(d)` = largest not-amplitude onto a label d holds.
`s(d) = A_X(d) · (1 − N_Y(d))`. **Ranking:** s descending, then run 10's frozen SN score (linear, λ = 0.25), then corpus order. A query where X abstains is ranked exactly as SN.
All `r` are `< 1` in RV (Steven's rule); the flat ablation below breaks this on purpose.

## 4. Arms (all share the same SN fallback and the same parse)
| Arm | What it is |
|---|---|
| **RV (primary)** | the method above with the frozen tuned parameters |
| RV-noNot | RV without the not-link (Y enters only through the SN fallback) |
| RV-noH | RV with D = 0: no hypernym/hyponym hops (identity, lookup, head, synonym only) |
| RV-flat | RV with every modulus set to 1 (rotation only, no decay; `r_not` = 1); ties among routes then fall to the SN order |
| RV+E | RV plus one extra step type outside OEWN: input form → each of the 10 MiniLM-nearest registry labels (run 10's pool), modulus `r_emb · max(cos, 0)` [I, an extension of P5; secondary only] |
| SN | run 10's tuned soft negation (reference; re-computed, must reproduce run 10) |
| N0 | run 10's OEWN core-hit arm (reference; re-computed, must reproduce run 10) |
| ORACLE | published alignment map (ceiling; reproduces run 10) |
| SHUF | ORACLE with the label → document map permuted (run 10's seed 10 permutation; reproduces run 10) |
The ablations use RV's frozen parameters with one component removed; they are **not** re-tuned. XE/XE-abs are not re-run (they need the cross-encoder; their run 10 numbers are quoted as context only).

## 5. Tuning (tune.jsonl only, S corpus, R@1) [I]
Grid: `D ∈ {1, 2}`, `θ ∈ {0, 0.25, 0.5}`, `r_not ∈ {0.5, 0.9, 0.99}`, `r_syn ∈ {0.99, 0.95, 0.9}`, `r_hyp ∈ {0.9, 0.7, 0.5, 0.3}`, `r_head ∈ {0.9, 0.7, 0.5, 0.3}` (864 settings).
The single best tune R@1 is frozen; ties go to the first in this order: D ascending, θ descending, then each r grid in the listed order (larger first). Then, with RV frozen, `r_emb ∈ {0.9, 0.7, 0.5, 0.3}`
for RV+E (same tie order). Before the grid, **Z5t**: SN tuning is re-run on tune and must reproduce run 10's table exactly (setting λ = 0.25, tune R@1 0.223).
The frozen values are written to `data/run11-params.json` and **committed before eval is read**. Grid R@1 values are reported in `results/run11-tune.json` (tune, seen).
With 864 settings on 300 queries the tune R@1 of the winner is optimistic; only eval numbers are results.

## 6. Metrics and statistics (as run 10, seed 11)
* **Primary metric: R@1**, on all 1,000, on U (276) and on L (724); also MRR and R@2; Uc/Um reported.
* Paired bootstrap over queries, 10,000 resamples, **seed 11**; primary comparisons with **98.33 % intervals** (Bonferroni over three), everything else 95 %; the 95 % interval is
  also shown for the primaries. Sensitivity with every comparison: cluster bootstrap by relevant document (seed 12 internally, as run 10's code uses seed + 1).
* "A beats B" = point estimate higher and the paired query-level interval excludes 0; "tie" = whole interval within ±0.03; otherwise "not shown". A "beats" that holds only at query level is worded so.
* **Power:** on all 1,000 the 98.33 % half-width is about ±0.04 (run 10: N0 − SN 95 % [+0.020, +0.052]); on U (276) about ±0.07, so on U only "beats" or "not shown" are realistic.
* Abstain and resolver diagnostics per arm, X and Y parts: abstain rate (all, U, L), top-label accuracy against the alignment (all, U, L, among resolved with Wilson 95 %).

## 7. Primary comparisons (S corpus, eval.jsonl), direction RV > reference
* **P1** RV beats SN on **all** 1,000 queries.
* **P2** RV beats SN on **U** (n = 276).
* **P3** RV beats N0 on **all** 1,000 queries (what routes with decay add beyond core hits).
Secondary (95 %, labelled): RV − RV-noNot (does the not-link help), RV − RV-noH (do hierarchy hops help), RV − RV-flat (does decay help), RV+E − RV and RV+E − SN, on all / U / L;
ORACLE − RV (remaining gap); SN − SHUF (Z4b). Control on O: RV − SN, RV − N0, RV − RV-noNot.

## 8. Sanity bars (checked in phase A, before any comparison is computed)
* **Z2** ORACLE R@1 on S eval ≥ 0.99.
* **Z3** on O: RV R@1 ≥ 0.99, and RV's top-label accuracy on the X part ≥ 0.95 (verbatim labels must resolve by the identity route).
* **Z4a** shuffled labels with random fallback (set logic, 20 permutations): max R@1 ≤ 0.06. **Z4b** SN − SHUF interval excludes 0 (reported, not a defect trigger).
* **Z5** the re-computed SN, N0, ORACLE, SHUF reproduce run 10's per-query R@1 vectors on S and on O exactly (pipeline identity). **Z5t** (before tuning) as in section 5.
* **Z6 transport** (the mechanism as implemented): for every route used on eval, the label decoded from the phase of the explicit complex product equals the route's target label
  (100 %), `| |z| − ∏r | < 1e-9`, and the document scores from the explicit routes equal the fast path's (max difference < 1e-9).

## 9. Stop rules
1. Order: Z5t → tuning on tune → commit `data/run11-params.json` → score eval once (phase A bars, then every arm) → report. The score stage refuses to run if `results/run11-results.json` exists.
2. The first failed bar stops: no comparison is computed, **nothing is fixed and re-run**. A change would be an amendment committed before a new, exploratory run.
3. A crash before results are written may be re-run with identical settings and is logged in the report.
4. Nothing is chosen on eval. Anything beyond this file is post hoc and labelled so.

## 10. Leakage caveat and limits (fixed now)
* RV uses exactly the OEWN relations whose overlap with Gemini's renaming was measured in run 10 (strict 23.5 % synonym or direct relation; 12.2 % direct hypernym/hyponym).
  A gain on L or on all queries can be shared lexical knowledge, not meaning. **On U, OEWN is mostly blind** (266 of 276 U queries have a phrase OEWN lacks), so RV mostly falls back to SN there,
  and P2 is expected to be "not shown"; the head-word step and the RV+E step are the only ways RV can act on Um.
* Run 10's lookup rules were developed while looking at all 1,066 renamings (declared design leak); the step types mirror the run 10 tiers.
* Parameters are tuned on tune, which shares attribute vocabulary with eval; ties and the grid are fixed above.
* No claim about meaning in general; no paper claim. A positive result means "this mechanism, over OEWN, helps on LIMIT's renaming".

## 11. Predictions (before running) [I]
* Z2–Z6 pass. P1: more likely "beats" than not (N0 already beat SN by +0.036 on all; RV adds hypernym and head routes). P2: "not shown". P3: coin flip.
* RV-noNot is lower than RV on all queries (the not-link removes the wrong document when Y resolves). RV-flat is lower than RV (decay orders the routes). RV+E is the only arm that might move U.

## Amendment log
* v1 (this commit): first draft, before the council critique and before any scoring.
