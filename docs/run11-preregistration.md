# Run 11 pre-registration (v3): rotation-vII as a route of why-links (phase yes/no, modulus decay, commitment ticks)

Written and committed **before any run 11 scoring**. Date 2026-12-10 (Europe/Berlin). Written by Moin. v1 (`f263c18`) and v2 (`1e0889f`) are replaced; see the amendment log.
Tags: **[S]** Steven's words or decisions (quoted); **[I]** Moin's choices. Nothing in run 11 has been scored. Before this file: synthetic self-tests and one timing call on `tune.jsonl` (v1 runner) that read no relevance.
Council: round 10 (v1 critique and DMP rethink, StevenHrovat/council `2026-12-10-round10-limit-dmp-rethink.md`) and round 12 (phase check of v2, two calls each; StevenHrovat/council `2026-12-10-round12-limit-run11-phase.md`).

## 1. What is tested
**[S]** Core rule: a meaning step is `r·e^{iφ}`; rotation = lossless transport, `r < 1` = decay, both at every step. vII: "The phase is ultimately linked to one Label ... The meaning step is the
hierarchical order, related to the meaning-net of the query, by which the chain/route from input form to output meaning+identity can be constructed." P6: "not" is a direct link onto the label it excludes.
v1.2: "Two parts should always be linked through a why, so the count has meaning so sky and blue through i.e. color"; "The phase should be yes/no to a relational why imo".
**[I]** reading (to be confirmed by Steven, `docs/vII-definition-v1.md` §9): every link is a triple (A, why, B) with phase 0 (yes) or π (no) and a decaying modulus.

**Question:** on LIMIT-small-synonyms (S), does a retrieval built only from why-links (OEWN relations as named whys, the query's own why "likes", "not" as the no-answered direct link, commitment ticks)
beat run 10's OEWN core-hit arm N0 and the tuned baseline SN, and does each part (the no-phase, decay, ticks) change rankings where it can act?

**What this run can and cannot show (fixed now).** Round 10 established that on S the document counts are uniform (1,004 of 1,068 labels in exactly 2 documents, 64 in 1), so counts cannot identify labels;
everything rests on the meaning links (here OEWN). OEWN links overlap with Gemini's renaming (strict 23.5 %) and are almost absent on U (266 of 276 U queries have a phrase OEWN lacks). So a gain on all
queries or on L is "OEWN shares LIMIT's renaming knowledge", not meaning in general; on U the method mostly falls back to SN. The phase here is binary (on the reals the unit circle is ±1, D6 II.0g), so its
measurable work is the sign of the not-link: a no-link subtracts from, and on the same document cancels, a yes-link. That is what the phase ablation tests; nothing beyond that is claimed for the rotation.

## 2. Data (unchanged from run 10)
`data/run10-butnot/tune.jsonl` (300; U 68, L 232), `eval.jsonl` (1,000; U 276, L 724; Uc 10, Um 266); hashes in `docs/run10-preregistration.md`. Corpora S (primary) and O (control).
Registry = distinct item strings of the corpus searched. OEWN 2025 with run 10's lookup (`code/run10_leakage.py`).
**Banned in RV, its ablations and every reference arm (set-construction artefacts, round 10 N2; the only exception is the flagged RV+X):** any rule that "not" must exclude something, any X–Y pairing structure across queries, |D| = 2 or any count read from the query protocol.

## 3. The method, RV [I]
* **Why-links from OEWN (all answered yes, phase 0):** head word "is a kind of" (modifier dropped; modulus `r_hyp`), synonym "is the same as" (same synset, different string; `r_syn` = 0.95 fixed),
  hypernym / instance hypernym "is a kind of" and hyponym "has as a kind" (`r_hyp` per hop). Whole-phrase lookup and identical normalised forms are not meaning steps (modulus 1).
  Route = up a hypernyms then down b hyponyms through a common ancestor, `a + b ≤ D`; per (phrase, label) the route with the largest modulus counts. Route value `z = ∏ r_j e^{iφ_j}`.
* **The query's why, "likes":** E0 unit = (document, likes, label). For "Who likes X but not Y?": X's route ends with (person, likes, label) **answered yes** (φ = 0, r = 1);
  Y's route ends with the direct link (person, likes, label) **answered no** (φ = π, modulus `r_not`).
* **Abstain:** label amplitudes below `θ` are dropped; a phrase with none left has no route.
* **Commitment tick:** a phrase whose best label modulus exceeds its second best by at least `τ_c` is committed: that link becomes certain (modulus 1), the other candidates are dropped (count + 1).
  No cross-query state and no exclusivity in RV. **Declared (round 12):** in RV a tick is hard top-1 selection above a margin; its count is not read by anything; its ablation also changes
  cancellation (committed moduli become 1); RV-flatDecay also lowers the commit rate (reported); a single-candidate phrase (second best 0) can be committed.
* **Document amplitude:** `Z(d) = z_X(d) + z_Y(d)`, with `z_X(d)` = best yes-route of X into a label d holds and `z_Y(d)` = best no-route of Y into a label d holds. Score `Re Z(d) = A_X(d) − r_not·N_Y(d)`.
  A document holding both X's and Y's label cancels (`1 − r_not` → 0 as `r_not` → 1); a document holding only Y goes **below** documents with no link at all, even when X has no route.
  Ranking: score descending, then run 10's frozen SN score (linear λ = 0.25), then corpus order. With no route for X or Y the ranking equals SN.
* **Where the phase acts, and where it cannot (round 12).** Every OEWN why-link is answered yes, so the only π is the final likes-link of Y: the phase acts as a sign on Y's amplitude, through the coherent
  sum with X's. Composition (no·no = yes) is **outside this design**: no route can hold two no-links. RV and RV-gate differ where X has no route but Y does, **and** where both have routes with
  `0 < A_X < r_not·N_Y` (RV goes below 0, the gate stays ≥ 0).
* **What the not-link test measures (round 12, C7).** By the set builder (`code/run10_make_set.py` l. 34 and l. 50: pairs with exactly one common document, and exactly one in docs(X) \ docs(Y)),
  in every query the non-relevant holder of X also holds Y. RV does not assume this (it uses only the query's words), but it means the not-link pays off whenever Y resolves correctly;
  RV − RV-noNot is therefore reported split by whether RV's top label for Y is right (post-hoc diagnostic, alignment used after scoring).
* **Decay is separate from negation:** hop moduli (`r_hyp`, `r_syn`) carry decay; `r_not` carries the strength of the no-link; they are separate parameters and ablated separately.

## 4. Arms
| Arm | What changes from RV | Role |
|---|---|---|
| **RV** | (the method) | primary |
| RV-phase0 | the not-link answered **yes** (φ = 0): Y's amplitude adds instead of subtracting | **wiring check** of the sign (not evidence) |
| RV-gate | v1's real gate `A_X·(1 − r_not·N_Y)` instead of the phase sum | additive phase sum vs multiplicative gate |
| RV-noNot | no not-link (Y enters only through the SN fallback) | signed no-link vs none |
| RV-flatDecay | hop moduli set to 1 (`r_hyp` = `r_syn` = 1); `r_not`, `θ`, `τ_c` unchanged | decay ablation |
| RV-noTick | no commitment (`τ_c` = ∞) | tick ablation |
| RV+X | **flagged, set-construction knowledge (one-to-one renaming, closed vocabulary):** causal stream over the file order (also reported for two shuffled orders, seeds 1 and 2); commits are written into an E0 alias table (later occurrences reach the label in one hop at modulus 1), a committed label is taken for every other phrase, and X and Y in one query are distinct; phrases are committed in order of their margin | secondary, flagged |
| RV+E | adds one link without a named why: input form → each of the 10 MiniLM-nearest labels, modulus `r_emb·max(cos, 0)` | secondary, flagged (no why) |
| SN, N0, ORACLE, SHUF | run 10's arms, recomputed (must reproduce run 10 exactly, Z5) | references |
Ablations use RV's frozen parameters (not re-tuned). XE/XE-abs are quoted from run 10 only.

## 5. Tuning (tune.jsonl only, S corpus)
Grid (108): `D ∈ {1, 2}`, `θ ∈ {0.3, 0}`, `r_hyp ∈ {0.9, 0.7, 0.5}`, `r_not ∈ {0.99, 0.9, 0.5}`, `τ_c ∈ {0.4, 0.2, 0.05}`; `r_syn` = 0.95 fixed. Selection: highest tune R@1; ties by tune MRR; then the first in the
listed order (D, θ, r_hyp, r_not, τ_c, each in the order written). Then `r_emb ∈ {0.9, 0.5}` for RV+E with RV fixed. Before the grid, **Z5t**: SN tuning on tune reproduces run 10's table exactly.
Reported: the whole table, the plateau size (settings with the same R@1, and with the same R@1 and MRR). Frozen values go to `data/run11-params.json`, committed before eval is read.

## 6. Metrics and statistics
* **R@1** on all 1,000, U (276), L (724); Uc/Um, MRR, R@2 reported. Paired bootstrap over queries, 10,000 resamples, **seed 11**, 95 %; cluster bootstrap by relevant document as sensitivity.
* "A beats B" = higher point estimate and the paired 95 % interval excludes 0; "tie" = whole interval within ±0.03; else "not shown"; "beats at query level only" if the cluster interval includes 0.
* **Rank-change counts (Lesson 4):** for each ablation, the number of eval queries whose full ranking and whose rank-1 document differ from RV's, (a) among the queries where the ablated part can act
  (not-link ablations: Y has a route; decay: X or Y has a route; ticks: RV committed a phrase) and (b) over all 1,000. For RV-gate, RV-phase0 and RV-noNot, rank-1 changes also in three
  strata: (a) X and Y routed, (b) X not routed, Y routed, (c) Y not routed (must be 0). Also the number of queries where RV and N0 differ at rank 1.
  A "did no work" verdict may be an artefact of the tie order (which prefers D = 1 and τ_c = 0.4 among equal tune scores); the plateau is reported so this can be judged.
* Resolver diagnostics per arm: abstain rate (X, Y; X on U and L), top-label accuracy against the alignment (X, Y; X among resolved with Wilson 95 %), commit rates.

## 7. Comparisons (S corpus, eval.jsonl)
* **Primary: RV beats N0 on all 1,000 queries.** (One primary. N0 already subtracts Y's core hit as a hard set difference, so RV − N0 is what why-link routes, the additive signed
  no-link, decay and ticks add beyond run 10's core hits together; RV-noNot − N0 (secondary) is read for routes alone. RV vs SN is secondary because N0 already beat SN on all.)
* Secondary (labelled): RV − SN; RV − RV-phase0, RV − RV-gate, RV − RV-noNot, RV − RV-flatDecay, RV − RV-noTick, RV-flatDecay − RV-noTick; RV-noNot − N0; RV+X − RV; RV+E − RV, RV+E − SN; N0 − SN; ORACLE − RV; SN − SHUF; each on all / U / L.
  Control on O: RV − SN, RV − N0, RV − RV-phase0.
* **Falsifiers (each reported):** the primary is not "beats"; RV − RV-noNot is not positive (the signed no-link does not help); RV and RV-gate never differ at rank 1 (the additive phase sum
  does nothing beyond a gate). RV-phase0 is only a wiring check (RV − RV-phase0 must be positive, or the sign is mis-wired).
  A part whose ablation changes no ranking where it can act is reported as "did no work on this set".

## 8. Sanity bars (phase A, before any comparison is computed)
* **Z2** ORACLE R@1 on S eval ≥ 0.99. **Z3** on O: RV R@1 ≥ 0.99, and RV's top-label accuracy ≥ 0.95 for X **and** for Y. **Z4a** shuffled labels with random fallback: max R@1 ≤ 0.06 (20 permutations).
  **Z4b** SN − SHUF interval excludes 0 (reported, not a defect trigger).
* **Z5** recomputed SN, N0, ORACLE, SHUF reproduce run 10's per-query R@1 on S and O exactly. **Z5t** as in section 5.
* **Z6 (code check, not evidence for the mechanism):** for every RV route on eval, the explicit complex product of its actual why-links **including the final likes-link** (yes for X; no with `r_not`
  for Y) equals `+∏r` for X and `−r_not·∏r` for Y, and the document score equals `Re Z(d)` (both within 1e-9).

## 9. Stop rules
1. Order: Z5t → tuning → commit `data/run11-params.json` → a crash-only dry run of the score stage on **tune** (no eval read; output discarded; logged) → score eval once → report.
   The score stage refuses to run if `results/run11-results.json` exists.
2. The first failed bar stops: no comparison is computed, nothing is fixed and re-run.
3. A crash before results are written may be re-run with identical settings; every launch is logged in the report.
4. Nothing is chosen on eval; anything else is post hoc and labelled.

## 10. Limits (fixed now)
* OEWN leakage (above); the lookup rules were developed on all 1,066 renamings (declared design leak, run 10).
* The tune set shares attribute vocabulary with eval. 108 settings on 300 queries: the tune winner is optimistic and sits on a plateau; the tie rule is a prior.
* The why-link reading is Moin's and awaits Steven's confirmation; the binary phase reduces to a sign on the reals.
* RV+X uses public knowledge of how the synonyms were made (one-to-one) and the causal order of the eval file; it is never a primary claim.

## 11. Predictions [I]
Bars pass. Primary: more likely "beats" than not, small (+0.01 to +0.04), mostly on L. RV − RV-phase0 clearly positive (wiring). RV − RV-noNot positive, almost all of it where Y's top label is right.
RV vs RV-gate: small; differences in strata (b) and in (a) where `A_X < r_not·N_Y`. Decay: few rank-1 changes. Ticks: few rank-1 changes. RV+X: small and order-dependent. U: ties with SN.

## Amendment log
* v1 (`f263c18`): first draft (per-label phase 2πk/K). Council round 10 found the phase decorative (it telescopes; v1 = a max-product WordNet path score), P1 a re-test of leakage, the grid too fine,
  RV-flat confounded with hard negation. Then the round 10 rethink and Steven's answers (v1.2 addendum).
* v2 (this commit): why-links with binary phase (Steven 16:04, Moin's reading); one primary (RV vs N0); set-construction artefacts banned; ticks; RV+X flagged; grid 864 → 108 with MRR ties;
  decay separated from negation; rank-change counts; Z6 relabelled as a code check; Y top-label bar on O.
* v3 (this commit), after council round 12 (Opus, Neon; two calls each): RV-phase0 demoted to a wiring check; the informative phase tests are RV − RV-noNot and RV − RV-gate, with stratified rank-1
  changes; RV-noNot − N0 and RV-flatDecay − RV-noTick added; Z6 multiplies the full chain incl. the final likes-link; composition declared outside the design; ticks declared as hard top-1 selection;
  RV+X over three orders and named set-construction knowledge; the builder's pairing (C7) cited with RV − RV-noNot split by Y's resolution; the ban narrowed to all arms but RV+X; §11 corrected.
  Not adopted: an antonym why answered no (a why the lead has not approved; Opus raised and itself objected to it); averaging over plateau settings (tie order kept, plateau reported).
