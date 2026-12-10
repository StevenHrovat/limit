# vII definition v1 (Steven, 2026-12-10) and how the existing code relates

Date: 2026-12-10 (Europe/Berlin). Written by Moin. Tags: **[S]** = Steven's words, quoted verbatim; **[I]** = Moin's reading; **[code]** = what the code does, checked by reading it.
No experiment was run for this document, no arm was scored, and it makes no paper claim. Row 45 of `DMP_REPORT.md` (the vII / vIIs term row) pointed to "my interpretation, the weakest link of this report";
it now points here.

## 1. Steven's words, verbatim [S]
Steven, 2026-12-10:

> "That rotation is also the core of the vIIs for limit!"

What "rotation" means here, as stated with this quote: a step is the complex multiplication by `r·e^{iφ}`. The phase `φ` rotates losslessly, which is transport.
The modulus `r < 1` shrinks, which is decay. Steven set this as the core mechanism for every DMP throughline. Gravity PR #101 (`docs/guid-v9/drafts/d6-claim09/ComplexRotation.lean`, merge `ee7a830`) proves the algebra:
the product's modulus is `∏ r_n` and its phase is `Σ φ_n` (Lean theorems `prod_step`, `prod_norm`, `arg_prod`, `unit_part_prod`; axioms only `[propext, Classical.choice, Quot.sound]`,
from the logged axioms list). The Lean file itself adds one limit: the product over infinitely many steps tends to 0, which has no phase; the phase is carried exactly at every finite number of steps.

> "The phase is ultimately linked to one Label, which may be filled with anything a vBox can be. The meaning step is the hierarchical order, related to the meaning-net of the query, by which the chain/route from input form to output meaning+identity can be constructed."

## 2. Moin's reading, confirmed by Steven ("Sounds like you understand") [I]
* Each phase points to exactly one label (fillable with anything a vBox can hold).
* A meaning step is one move along the hierarchy of the query's meaning net.
* Retrieval builds the route of steps from the input wording to the output meaning plus identity.
* Each step rotates the phase toward the next label, and the modulus shrinks a little per step.
* A true synonym is the same label at nearly full modulus.
* A hypernym or hyponym hop (Cathedrals → Churches) arrives with a smaller modulus, not as identity.
* The step order can come from the OEWN hierarchy.

## 3. How the Lean algebra constrains a route [I, from the Lean statements]
A route of N steps multiplies by `∏ z_n` with modulus `∏ r_n` and phase `Σ φ_n` (proved, above). Consequences for the reading, which are interpretation:
* The **phase** of the whole route says *which label* (the "one label"), and transport is lossless: the modulus of the steps does not change it.
* The **modulus** of the whole route says *how much* the route lost on the way. It cannot tell apart two routes that lead to the same label by different paths if their product of moduli is equal; and a route with any step of modulus 0 is lost entirely.
* The modulus is the natural place for "synonym vs hypernym hop": the same target label, smaller modulus.

## 4. How the existing code relates [code]
Files: `code/dmp_layered/transcoder.py`, `code/dmp_layered/gg.py`, `code/dmp_layered/vii.py`, `code/dmp_layered/etm.py`, `code/dmp_layered/vetm.py`.

### 4.1 Matches
* **Complex codes, rotation-invariant composition.** `gg.as_complex` reads a real code of even length 2m as m complex numbers. `gg.compose` composes a query code with a document code by complex multiplication with the other side and takes the modulus: `abs(sum_k conj(q_k)·d_k)`. This is invariant under multiplying either side by a unit complex number, so the **overall phase is dropped and only moduli survive**. That matches "the modulus shrinks, the phase is lossless transport" on the modulus side; the composition does not use the phase for anything.
* **Leading phase removed.** `gg.gg_content` rotates each complex code so that its leading component is real and non-negative; `gg_pack` then drops the now-zero imaginary part of that leading component. `transcoder.py` uses exactly this path when `gg=True` (comment: "vIIs read as complex codes, leading phase removed (the GG content)"). This matches Steven's earlier sentence about GG ("GG is just the content part of any external IM, so the thing that survived rotation", 2026-12-09, DMP_REPORT glossary).
* **A factor per step, multiplied along the way.** `transcoder.py` computes `fac = clip(c, 0, 1)²` at each layer boundary and passes `new_mass = fac · mass`, with a check of the ledger law. A product of per-step factors in [0, 1] is the same shape as `∏ r_n`.
* **A later, different Steven sentence on vII (vii.py docstring, 2026-12-09, relayed):** "vIIs are the defined encoding/decoding pattern for each hyper layer ... An IM wire contract should be roughly a vII." That is the *codec* reading used in run 3 (binary XOR plus dropping leading zeros; `NumericVII` encode/decode by nearest code). It is not in conflict with the new sentence, but it is not the same thing: the codec reading is about packing and unpacking, the new one is about a route of meaning steps.

### 4.2 Differs
* **No phase carries a label.** In the code a vII is a list of clause vectors (clause-level multi-vector, "one stored identity vector per item"); the phase only appears as the leading component that is removed. Nothing in the code maps a phase to "exactly one label", and nothing builds a route of steps: the transcoder takes the maximum similarity over a document's clauses (`maximum.reduceat`), not a chain of hops.
* **Factor, not modulus of a step.** The code's `fac` is `clip(c,0,1)²`, a clipping of a correlation, not the modulus `r` of a complex step. It is in [0, 1] and multiplies, but it is not the same quantity. I have not checked whether any Lean statement relates the two; none is claimed here.
* **Real-valued per-clause score.** The reported clause-level results (DMP_REPORT section 1 and run 9: MaxSim) compare a query vector with each stored item by cosine. No decay, no step order, no OEWN hierarchy enters.

### 4.3 Earlier operational reading (row 45) vs this definition
Row 45 said: "a vII is one stored identity vector per item (clause) of a document". Under this definition that reading is at most the storage side of one label. The new definition adds the route of steps, the phase-to-label link, and the decay per hop. I have not decided whether "vII" names one step, one label, or one codec; see open parameter P7.

## 5. Open parameters (named, no values chosen)
| # | Parameter | What is open |
|---|---|---|
| P1 | **Modulus cost of one hop** | How much modulus a synonym hop, a hypernym hop and a hyponym hop cost, and whether the cost is per hop type or per OEWN edge. Undecided. |
| P2 | **Modulus floor / decay rule** | Whether every step must have `r < 1`, whether a zero-step or a minimum route modulus is allowed, and whether routes with many hops are penalised more than routes with one hop. Undecided. |
| P3 | **Phase-to-label map** | How a phase names exactly one label: a phase per label on the unit circle, a discrete slot, or a phase in a multi-dimensional complex code. Undecided; a unit circle holds only a continuum of phases, and labels need to be separable. |
| P4 | **Route construction** | How the route from input wording to output label is built: shortest OEWN path, path with best product of moduli, or a route that can go sideways (siblings). Undecided. |
| P5 | **Meaning net of the query** | What the "query's meaning-net" is made of (the attribute in "Who likes X?", its OEWN neighbourhood) and whether the query's own net is built at ingest or at query time. Undecided. |
| P6 | **"But not"** | How negation is represented: as a phase shift of π (a sign flip), as a separate label with a "not" tag, or as a set difference outside the rotation. Undecided. |
| P7 | **What "vII" names** | One step of the route, one label, or the codec/wire contract of a layer (the 2026-12-09 sentence in `vii.py`). Undecided; Steven to say. |
| P8 | **Identity** | How "output meaning + identity" splits: is identity the document set holding the label (the E0 store of run 9), or a further tag? Undecided. |
| P9 | **Abstain** | Whether a low final modulus means "unsure" (the abstain of run 10) and where that threshold lies. Undecided. |

## 6. Run 11 sketch, not pre-registered
**Sketch only.** The pre-registration is a separate later step, needs Steven's go, and must be committed before any scoring. Nothing here was run or scored.

**Idea [I].** A *route-building rotation-vII arm*: at ingest, each registry label gets its OEWN neighbourhood with a relation-typed edge (synonym / direct hypernym / hyponym / 2-step), from the 2025 edition as fetched by `code/run10_fetch_oewn.py`. At query time, from the query attribute X, a breadth-first walk over these edges builds candidate routes to registry labels; each route is assigned the product of its per-hop moduli (P1, P2) and each label's phase points to that label (P3). The label with the largest final modulus is resolved to, or abstains below a threshold (P9). Unlike the judge in run 10, this needs **no model judge**; the hop costs are the only design parameters.

**How it could be tested against run 10's frozen sets** (unchanged files, hashes in `docs/run10-preregistration.md`): `data/run10-butnot/tune.jsonl` (300) and `eval.jsonl` (1,000), the run 10 arms SN, XE, XE-abs, N0, ORACLE, SHUF. Note that run 10's judge arms (JN, JN-f, J0) are stopped by the failed judge self-check (DMP_REPORT section 16), so a comparison with them is not available.
* The hop costs and the decay rule would have to be fixed **on `tune.jsonl` only**, and frozen before `eval.jsonl` is read; otherwise the design leak that was declared for run 10 (lookup rules developed on all pairs) repeats.
* Comparisons that could be pre-registered later: route-vII against SN (tuned soft negation), against XE-abs (cross-encoder with abstain), and against N0 (OEWN core hits only), on `eval.jsonl`, with the run 10 strata U / L / Uc / Um. The U-stratum caveat stands: of 276 eval queries in U only 10 have all four phrases found in OEWN (DMP_REPORT 16.2), so on U an OEWN-based route can seldom exist.
* Possible diagnostics (no bar): the share of queries for which any OEWN route reaches a registry label; the modulus distribution of synonym routes versus hypernym routes; whether a hop-cost setting on tune transfers to eval.
* Blockers before any pre-registration: P1–P9 above, in particular how "but not" is represented (P6), and whether a stronger judge is wanted instead (DMP_REPORT 16.5, R2).

## 7. What this document does not claim
* It does not claim that the route reading is implemented, or that it would beat any arm.
* It does not decide any open parameter.
* It does not change any earlier run result. Row 45 of DMP_REPORT is a pointer update only.

## 8. Addendum v1.1 (2026-12-10): P6 decided by Steven
Date 2026-12-10 (Europe/Berlin). This addendum records one author decision; everything above is unchanged.

Moin asked (2026-12-10): "by 'direct link' for 'not', do you mean that 'not' should hook straight onto the label it excludes, as its own step in the chain?"
Steven's answer, verbatim **[S]**:

> "Yes! We try to map every meaning, not is an important part of that."

Earlier the same day Steven had remarked that "the not direct link, and in general the organization, seems to still be lacking, since the recall does not seem particularly great..." (verbatim **[S]**).

**P6 is therefore decided: "not" is a direct link.** It hooks straight onto the label it excludes, as its own step in the chain. Of the three options listed in section 5
(phase shift of π, a separate label with a "not" tag, a set difference outside the rotation), Moin reads it **[I]** as closest to the second: a step *inside* the chain,
tagged "not", whose target is the excluded label; it is neither a phase half-turn nor a set difference outside the rotation. How that step is turned into numbers in run 11 (its modulus, how it lowers a document's score) is Moin's choice, documented in
`docs/run11-preregistration.md`, not Steven's. **P1–P5 and P7–P9 stay undecided by Steven**; run 11 fixes working values for P1–P5 and P9 on the tuning split only, labelled as Moin's.

## 9. Addendum v1.2 (2026-12-10, 16:04): Steven's answers on the "why", the phase and the testbed
Date 2026-12-10 (Europe/Berlin). Everything above is unchanged. Questions came from the council round 10 rethink (`docs/dmp-rethink-2026-12-10.md`). Steven's answers, verbatim **[S]**:

* Q1 (does "not" also flip the phase?): "Two parts should always be linked through a why, so the count has meaning so sky and blue through i.e. color"
* Q3 (can the phase depend on the step type?): "The phase should be yes/no to a relational why imo"
* Q4 (testbed): "Both in parallel" (LIMIT and Adhara; the Adhara MCP is built separately).

Q2 (may the public one-to-one property of the renaming be used?) was not put to Steven; Moin decided: **only as a separate, flagged arm** (not Steven's decision).

**Moin's reading of these words [I], to be confirmed by Steven:**
* Every link is a triple (label A, why-relation R, label B), e.g. (sky, color, blue).
* The phase is binary per link: 0 = yes, the relation holds; π (a half-turn) = no, the relation explicitly does not hold. So "not" is a direct link through its why, answered no (phase π).
* The phase is **not** a function of the step type (the ±α step-type phase from the rethink is dropped).
* The modulus still decays per hop (transport and decay together); the count only has meaning through the why.
* On LIMIT the why is in the data ("likes" in "Who likes X?"); OEWN relations name their why (hypernym = "is a kind of", synonym = "is the same as").
* P6 (v1.1) and this reading together: "X but not Y" = the link (person, likes, X) answered yes and the direct link (person, likes, Y) answered no.
