# DMP-native rethink of the LIMIT approach (council round 10, 2026-12-10)

Written by Moin. **Nothing was scored for this document; it decides nothing.** Full record (private): StevenHrovat/council `2026-12-10-round10-limit-dmp-rethink.md`, primer
`round10-rethink/primer.md`, teaching preamble `LESSONS.md`. Run 11's draft pre-registration (PR #6, branch `run11-prereg`, `f263c18`) stays **unmerged and unfrozen**; its draft runner is on
branch `run11-code-draft` (`9f20ae9`), unused.

## Why a rethink
Steven asked (2026-12-10) for "a deep rethink, from the DMP-native primitives, on how we can be more "DMP-like" in our LIMIT approach. This should be a problem best solved through something that
just clicks." Before that, both council members had found the phase **decorative** in the run 11 draft: label phases 2πk/K telescope, only the modulus is scored, so the draft equals a max-product
WordNet path score.

## What was done
1. A neutral primer of 12 DMP-native primitives, each with its source (dmp constitution Axiom 3; gravity D6 §II.0 and claims 0.25 / II.0a–h; `ROTATION.md` quotes; im README; this repo's
   `docs/vII-definition-v1.md` and `DMP_REPORT.md` §2).
2. A teaching preamble (`LESSONS.md`): row 0.9 (both sides hold together in `r·e^{iφ}`), count-only transport decoded against E0, decay as uncertainty becoming certainty, "not" as a direct link,
   and "a primitive must change an output".
3. Opus and Neon separately: open rethink (call 1), cross-round with Moin's checked notes (call 2), final check of Moin's synthesis (call 3). One earlier cold Opus call is kept as a record.

## Findings
* **Both members independently reached one idea:** the renaming is a lossless one-to-one map (a permutation, D6 rule C8); only who-holds-what survives it (Axiom 3: only existence and count
  cross); so resolve the query names onto E0 labels jointly, committing the most certain pair per tick (count +1) and removing it for the others.
* **Construction leak (Moin, checked):** the structural constraints that made this look strong were generator knowledge. The run 10 "but not" pairs were *built* from original pairs with exactly
  one shared document (`docs/run10-preregistration.md`), so "not must exclude something", the X–Y query graph and |D| = 2 encode the answer's construction. Both members accepted this in call 2.
* **Counts in S are uniform (computed from the corpus alone):** of 1,068 labels, 1,004 are held by exactly 2 documents and 64 by 1 (46 documents, 45.0 items each). Counts therefore cannot tell
  labels apart. Taking primer item 1 literally ("nothing about the content can be said other than it's Existence/Count. This is why the en/decode needs to have a base E0 meaning embedding to map to"),
  on LIMIT-S **everything left is the en/decode against the E0 meaning embedding.** Both members agreed. The only leak-free structure left is the public one-to-one property of the renaming
  (stated in the LIMIT paper), i.e. exclusivity, which is construction knowledge and must be flagged.
* **Syntheses:** Opus: streaming E0 alias commitment (confident resolutions are written into E0 as aliases, reached in one hop by later demand; exclusivity flagged). Neon: per-query solver with
  phases on the step *type* (synonym 0, hypernym +α, hyponym −α) summed over routes. In call 3 Neon showed the ±α rule is inverted for LIMIT-S (a wrong sibling route returns to phase 0 and beats a
  true one-hop hypernym); Opus noted that a phase on the step type departs from "the phase is ultimately linked to one Label".
* **"Not":** both first modelled it as a half-turn; after the lead's decision was shown (direct link) both said a link (which label) and a sign (half-turn readout) answer different questions; the
  half-turn may not replace the link, and the sign is the lead's choice.
* **Verdicts (verbatim):** Opus: "The diagnosis is DMP-native. The arm is mostly a relabelled standard method". Neon: "S1 clicks as DMP-native, but S2 is a re-labelled standard method".
  Neon's objection: LIMIT-S "may simply be the wrong testbed for phase transport".

## Moin's judgement [I]
What clicks is the **diagnosis**, not a new arm: read literally, DMP says that a renaming transports only existence/count, that LIMIT-S's counts are uniform, and therefore that the result can only
come from the E0 base meaning embedding. The commit-per-tick idea (decay = uncertainty becoming certainty, the count rising by one per committed label) and writing commits into E0 as aliases
(Axiom 3: reorganise toward fewest hops over the demand) are the parts that are DMP-native and not standard per-query IR. The phase still does no measurable work on this benchmark unless it carries
something the label does not; the step-type phase is my reading and has a sign problem.

## Questions for Steven (open)
1. A sign (half-turn readout) on the not-link in addition to the direct link, or a plain exclusion?
2. May exclusivity from the public one-to-one renaming be used (flagged), or not?
3. Is a phase on the step type within "the phase is ultimately linked to one Label"?
4. Keep run 11 on LIMIT-S, where only the E0 meaning embedding is tested, or test the rotation where counts are not uniform?
