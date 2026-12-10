# Council round 4: pushing the LIMIT fork (2026-12-10)

Group: proof-approach discussion group (Moin, Claude Opus 5.5, Gemini 4 Neon). Steven's ask: "use your combined understanding to really push the limit fork, like I hope it can be :)".
Rules given to both: counsel not action; seats are lenses; no tools; invent nothing. No personal or health content in any brief (none was included).
Repo: StevenHrovat/limit, branch `run9-synonyms` (PR into `dmp-layered`). Moin's own view was recorded before the brief (`round4/moin-view.md`, below).

## Calls (per member, 3 each)
1. Brief: `round4/brief1.md` (state of runs 1-8 + the new fact that LIMIT-small-synonyms is public). Answers `opus1.md`, `neon1.md`.
2. Exchange: other's answer + Moin's checks + Moin's draft plan (`ex-Opus.md`, `ex-Neon.md`, `checks.md`). Answers `opus2.md`, `neon2.md`.
3. Results of run 9 (`results-brief.md`). Answers `opus3.md`, `neon3.md`.

## One-liners (verbatim)
- [Opus, call 1] "The decisive test is synonym-LIMIT, but only against a BM25 baseline given the same synonym resource. Escaping the sign-rank bound alone is cheap, and BM25 already does it."
- [Neon, call 1] "Single-vector limits are easy to bypass; prove DMP solves combinatorial recall under paraphrase without LIMIT's template or a single-vector gate."
- [Opus, call 3, on the results] "On synonyms the E0 gate adds nothing, because the resolver alone limits performance (27% top-1; oracle 0.999). D2's only real gain is on composed negation, and it is small."
- [Neon, call 3, on the results] "D2 collapses to MaxSim on positive and conjunctive queries; its only observed gain is hard exclusion on negation, capped by 27.3% resolution."
- [Moin] "The synonym test is the honest one: meaning survives only as far as the encoder knows the synonym; E0 adds exact negation, nothing more yet."

## Disagreements (verbatim, call 2)
- [Opus] "DISAGREEMENT: Neon makes a 46-doc set carry the capacity claim. It can't: 46 docs only test meaning. Its multi-tier, BEIR-wide, ≥5-point bar also cannot be done in one run."
- [Neon] "DISAGREEMENT: Opus makes 46-doc synonym-LIMIT vs resolver-expanded BM25 (B5) the decisive test, but beating token-BM25 on template phrases only reflects exact-phrase matching while hiding that nearest-label D2 collapses into Clause MaxSim."
- Main open split after the results: next step. Opus: a stronger, decoupled resolver (cross-encoder over labels) so M2 can be tested at all. Neon: tuned soft-negation baselines first, to see whether the C-not gain survives.

## Moin's checks (accepted by both in call 2)
1. Opus "no confidence intervals" - run 8 has paired bootstrap intervals; runs 1-7 none.
2. Opus "2 of 6 win bars" - 3 of 9 by the report.
3. Neon "proved recall ceiling" - Weller et al. bound representable top-k sets; run 8's Recall@100 = Dense's by construction.
4. Neon "broken BM25" - ours is below BEIR on Quora/NFCorpus but above the paper on LIMIT; cause unknown.

## What the council changed in the plan
Claim renamed "meaning under the LIMIT structure" (Opus); 50k projection cut (both); B5 = BM25 + same resolver (Opus); oracle resolver + resolver accuracy (Opus);
MaxSim with the same parser as the causal ablation and the D2 = MaxSim identity stated in advance (Neon); generic-clause variant for template dependence (Neon);
bge-small as secondary replication only (both); composed queries (from Neon's objection: negation/conjunction is where a claim store could differ).

## Outcome (run 9, DMP_REPORT section 15)
M1 PASS (S: D2 0.303 vs BM25 0.108, Dense 0.086), M2 FAIL (D2 identical to MaxSim on all 1,000 S queries), M3-and FAIL (identical), M3-not PASS (+0.036 [0.014, 0.058]; bge +0.042),
M4 PASS, A1 sanity PASS, shuffled sanity FAIL as written. D2-oracle 0.999; resolver top-1 27.3 %.

## Threats to validity flagged
Template dependence of A1/run 2; our BM25 not calibrated to BEIR; one weak encoder (MiniLM, Quora in its training mix); no correction across runs; run 8 gains are reranking inside Dense top-100;
interpreted terms (vII, MW, GG); 46 docs test no capacity claim; C sets synthetic with one relevant doc; m(X) - m(Y) is a weak negation baseline.

## Questions for Steven
1. Next step: stronger resolver (Opus) or tuned negation baselines (Neon)? Moin would do the resolver first (it is where the 0.70 gap is), with a fresh C-not set and a tuned soft baseline in the same pre-registration.

## Full answers

### moin-view

# Moin's own view (recorded before the brief; not in the brief)
The strongest feasible test is O1, which I had marked as blocked: the paper's synonym version of LIMIT-small. A web search today (2026-12-10)
found it public on Hugging Face as `orionweller/LIMIT-small-synonyms` (cc-by-4.0; corpus entities replaced by synonyms, queries unchanged).
It breaks every exact-string arm by construction (A1, vBox identity check, BM25). The DMP claim worth testing: put meaning resolution at the
*label* level (query attribute -> nearest E0 item label, a classification over a small vocabulary), and keep the document sets symbolic
(E0 ID -> set of docs). The embedding then never has to represent a top-k set, so the sign-rank bound does not bite; only the encoder's
synonym knowledge does. Fair controls: same encoder as single-vector Dense and as clause MaxSim. My fear: clause MaxSim already does
per-document nearest-item matching, so a resolver arm may tie it; and 46 docs is tiny.

### opus1

**Position:** The decisive test is synonym-LIMIT, but only against a BM25 baseline given the same synonym resource. Escaping the sign-rank bound alone is cheap, and BM25 already does it.

**Is the question right?** Partly. The bound in the paper covers one vector per query and per document. Lexical, multi-vector and symbolic indexes are not subject to it. That means A1's 1.000 and BM25's 0.928 do not show anything "beyond the limit"; they never faced it. The claim worth testing is narrower: can DMP keep exact combinatorial capacity and also follow meaning (synonyms, paraphrase), where BM25 fails on meaning and single vectors fail on capacity?

**(a) Experiment**

The data is `LIMIT-small-synonyms` plus the original LIMIT-small as a paired control. With only 46 docs, R@10 and R@100 are close to trivial: R@100 is 1 for every system. So R@2 is the primary metric. Random R@2 is about 0.04.

Arms, all frozen before any test run:
- **B1** BM25, using a standard implementation such as Pyserini.
- **B2** Dense MiniLM, and **B3** a stronger small encoder (e5-small or bge-small; both should be feasible on CPU).
- **B4** Clause MaxSim (our multi-vector arm).
- **B5** BM25 with query expansion from *the same resolver DMP uses*. This is the key control: it separates the resolver from the architecture.
- **D1** A1 with exact IDs. We expect about 0; running it confirms the report's "OPEN".
- **D2** DMP with a learned resolver. At ingest, each document's attribute phrases are mapped to registry labels by an encoder or judge that never sees queries, qrels or the synonym list. Queries are resolved independently by the same resolver.
- **D2-shuffled** Same as D2 but with registry labels randomly permuted. This shows whether the structure is doing the work.

Primary bar, pre-registered: D2's R@2 on synonyms must beat the best of B1–B5. The gap is tested with a paired bootstrap over the 1,000 queries, and the 95% CI must exclude 0. D2 must also keep R@2 ≥ 0.99 on full LIMIT, so we see meaning and capacity together.

Failure is any of:
- D2 ≤ B5, meaning the resolver is the whole effect;
- D2 ≤ B4;
- D2 at or below its original-set score by the same ratio that BM25 loses.

**Scaling step (labelled as our construction):** apply a synonym map, generated and frozen before testing, to full LIMIT (50k docs). I am not sure the published 46-doc map covers the distractor attributes. Full scale is where single vectors are provably limited, so it is the only place where "meaning *and* beyond the bound" can be shown at once.

**Natural paraphrase:** rewrite the 1,000 queries ("Which people are into X?", "Who's a fan of X?") with an independent model or by humans, freeze the rewrites, and run every arm on them. Quora already suggests D2 will struggle here; that is the honest prior.

**(b) Threats to validity**
- **A1 vs. the generator:** A1 parses the same template that generated the data, so it measures construction, not meaning. The alias stress test used aliases from rules we wrote ourselves.
- **Our BM25 drifts from published numbers, both ways:** on full LIMIT it is above the paper (0.928 vs 85.7 R@2); on Quora and NFCorpus it is below BEIR's. Baselines are not standard.
- **Weak, possibly leaked encoder:** MiniLM-L6 is the only encoder and is weak, and Quora is in its training mix. Our "ColBERT-small-96" is not the paper's GTE-ModernColBERT.
- **Forking paths:** across 8 runs and several datasets, there are 2 passes out of 6 pre-registered win tests. Each run is pre-registered, but no correction across runs. No confidence intervals are reported.
- **Run 8 wins are reranking inside Dense top-100,** and the word-set check alone or a Dense+BM25 mix matches them. There is no cross-encoder or RRF-hybrid baseline.
- **Coverage:** E0 resolved only 16.75% of Quora queries, and resolved queries got worse.
- **Terms:** vII, MW and GG are our own readings of Steven's terms.

**(c) What would convince outside IR researchers**
- **Standard baselines:** Pyserini BM25 that reproduces BEIR numbers, e5/bge dense, ColBERT, a cross-encoder reranker, RRF hybrid, and doc2query/LLM expansion.
- **Reproducibility:** a public pre-registration hash, released code and frozen registry, CIs and paired significance tests.
- **Honest framing:** state in IR terms what DMP is. It looks like entity linking plus a symbolic index plus verification reranking, and the novelty has to be shown against that literature.
- **A fresh benchmark:** at least one held-out set nobody on the team has touched.
- **Costs:** floats per doc, latency, and resolver compute.

**(d) Strongest objection to my answer**
Even a clean D2 > B5 win on 46 documents may only show that our resolver does good entity linking on world-knowledge synonyms like Chaturanga = chess. Any system could bolt that on. And since the sign-rank bound never applied to symbolic indexes, "beyond the embedding limit" is a category error. The real contest is against hybrid retrieval with LLM expansion, and the existing results (Runs 3–8) give little reason to expect a win there.

### neon1

Single-vector limits are easy to bypass; prove DMP solves combinatorial recall under paraphrase without LIMIT's template or a single-vector gate.

**Premise check:** Beating Weller et al.'s single-vector bound alone proves little—BM25, ColBERT, and clause indices already violate the 1-vector/doc assumption. The real bar is beating *both* lexical methods (under paraphrase) and single-/multi-vector baselines (under combinatorial capacity) at matched bytes/doc, without a single-vector first-stage bottleneck.

### (a) Strongest next experiment (pre-registered)
Run a two-part benchmark on CPU (MiniLM-L6 plus at least one uncontaminated small open encoder, e.g., BGE-small or E5-small; I am unsure whether SPLADE fits comfortably in 15 GB RAM on 50k docs, so include it only if feasible):

1. **`LIMIT-small-synonyms` (46 docs, 1k queries) + two stress tiers:** 46 docs is too small to test first-stage retrieval. Run: (i) raw `LIMIT-small-synonyms`; (ii) **Scale-distractor tier**, adding 10k–50k synonym/natural distractor docs; and (iii) **Natural-prose tier**, rewriting the 46 docs from `"DOC likes ATTR."` lists into varied multi-sentence bios with paraphrases/synonyms.
2. **Natural-paraphrase IR check:** Full-corpus retrieval (measuring **Recall@100** and nDCG@10—not top-100 dense reranking) on uncontaminated BEIR sets (SciFact, FiQA, ArguAna).

**Arms (committed before measurement):**
- `DMP-E0-Exact`: exact registry IDs (sanity floor; expected ~0 on synonyms).
- `DMP-Unit-Open` (**primary**): template-free clause/proposition splitter + parallel hub/spoke index (no single-vector doc door).
- `DMP-Unit-Grammar`: same with `"DOC likes ATTR."` parser (quantifies template leakage).
- `Plain-Clause-Dense` (**causal ablation**): identical template-free splitter + standard dense ANN MaxSim, *without* E0 hub/verification.

**Controls:** Canonical BM25 (reproducing published BEIR scores), Single-vector Dense, Dense+BM25 hybrid (RRF), and ColBERT at matched floats/doc.

**Primary bar & failure rule:**
- *Pass:* `DMP-Unit-Open` beats Dense+BM25 and budget-matched ColBERT by ≥5 points R@2/R@10 across `LIMIT-small-synonyms` (raw, distractor, and natural-prose tiers), beats `Plain-Clause-Dense` by ≥2 points (showing E0 adds value), and matches or beats Dense+BM25 on BEIR full-corpus R@100 and nDCG@10.
- *Failure:* Gains collapse when `"DOC likes ATTR."` is removed; `DMP-Unit-Open` loses to equal-byte ColBERT; or `DMP-Unit-Open` merely ties `Plain-Clause-Dense` (meaning DMP reduces to ordinary clause chunking).

### (b) Threats to validity in existing results
- **Template exploitation (Runs 1–2):** Parsing `"DOC likes ATTR."` hardcodes LIMIT's synthetic schema; A1's 1.000 and Run 1's clause MaxSim measure parser-assisted list lookup, not general retrieval.
- **Inherited bottleneck (Run 8):** Reranking Dense top-100 cannot escape the single-vector recall ceiling Weller et al. proved.
- **Broken BM25 baseline:** Unexplained gaps below published BEIR BM25 invalidate BM25 and hybrid comparisons.
- **Contamination & single-encoder confound:** MiniLM-L6 trained on Quora duplicates; one encoder conflates model quirks with architecture.
- **Ablation collapse (Run 8):** Query-time word-set overlap (0.416 FiQA) beat answer-first ingest (0.411), leaving E0 storage unproven.
- **Undefined constructs:** Local interpretations of vII, MW transcoder, and GG channel risk post-hoc reframing.

### (c) What would convince outside IR researchers
- Exact reproduction of published BEIR BM25 baselines before claiming any win.
- One zero-template pipeline evaluated identically on synthetic, prose-rewritten, and BEIR benchmarks.
- Pareto comparisons against ColBERT, learned sparse, and Dense+BM25 reporting **bytes/doc, index time, and query latency** alongside R@2/10/100 and nDCG@10.
- Causal ablation proving E0 beats plain proposition/clause chunking.
- Multi-encoder replication, frozen pre-registrations, and paired significance tests.

### (d) Strongest objection to my own answer
My bar may conflate *demonstrating a representation beyond the single-vector capacity-paraphrase tradeoff* with *beating mature IR stacks on general BEIR from an 8-core CPU*. Worse, even `LIMIT-small-synonyms` tests atomic attribute lookup where proposition chunking naturally excels: if DMP's real value is verified claim structure (E0), `Plain-Clause-Dense` may tie it here simply because neither LIMIT nor FiQA demands relational binding, negation, or multi-hop claim verification.

### checks

## Moin's checks of round-4 first answers (against DMP_REPORT.md)
1. Opus: "No confidence intervals are reported" - partly wrong: run 8 reports paired bootstrap 95% intervals (10,000 resamples) for R8 minus every arm; runs 1-7 report none.
2. Opus: "2 passes out of 6 pre-registered win tests" - count not as in the report: win bars were run 2 A1 (SUCCESS), run 3 P1 (fail), run 4 B4 (fail), run 5 C5 (fail), run 6 K2 and N2 (fail), run 7 S2 (fail), run 8 R2 and R3 (pass): 3 of 9 by my count. The point (no correction across runs) stands.
3. Opus: "our BM25 is above the paper on full LIMIT (0.928 vs 85.7)" - correct.
4. Neon: "Reranking Dense top-100 cannot escape the single-vector recall ceiling Weller et al. proved" - the report confirms run 8 Recall@100 equals Dense's by construction; but Weller et al. prove a bound on representable top-k sets, not a recall ceiling on BEIR. The inheritance point stands; "proved" is too strong.
5. Neon: "Broken BM25 baseline ... invalidate BM25 comparisons" - on Quora/NFCorpus ours is below BEIR (0.728 vs 0.789 Quora); on LIMIT ours is above the paper's. Cause still unknown.
6. Neon: Run 8 "query-time word-set overlap 0.416 beat answer-first 0.411" - correct; the difference is not significant (-0.005 [-0.013, 0.002]).

## Moin's draft plan (for critique)
Primary set: published LIMIT-small-synonyms (46 docs, 1,000 queries); paired control: original LIMIT-small. Primary metric R@2 (R@100 trivial at 46 docs).
Registry for the DMP arm is built ONLY from the synonym corpus itself (labels = distinct item strings parsed from the documents), never from
the original LIMIT attribute list (that list is the query vocabulary: leakage). Resolver = an encoder's nearest label to the query's attribute.
Arms: BM25; Dense MiniLM; Dense bge-small (2nd encoder); clause MaxSim with the same encoder (= Neon's Plain-Clause-Dense, the causal ablation);
A1 exact (expect ~0); D2 = E0 + resolver (resolved label -> its verified doc set, rest by clause MaxSim); B5 = BM25 with the query expanded by
the resolver's label (Opus's key control); D2-shuffled (label->doc sets permuted). Paired bootstrap on the 1,000 queries.
Possible secondary (our construction, labelled): align original vs synonym LIMIT-small docs to get the published synonym map and apply it to
full LIMIT (50k docs) so capacity and meaning are tested at once. Known threat: most distractor attributes are not in the map, so the 46 relevant
docs would differ in style from the distractors.
Feasible on this box: CPU, ~36 GB disk, one run, no LLM-generated data unless frozen and labelled.

### opus2

**DISAGREEMENT:** Neon makes a 46-doc set carry the capacity claim. It can't: 46 docs only test meaning. Its multi-tier, BEIR-wide, ≥5-point bar also cannot be done in one run.

**Moin's checks of my answer**
1. Accepted. Run 8 does report paired bootstrap 95% intervals. My claim holds only for runs 1–7.
2. Accepted. I count 3 passes out of 9 win bars. The point I was making still stands: there was no correction across runs.
3. Accepted: our full-LIMIT BM25 (0.928) is above the paper's 85.7.

**Critique of the draft plan**
- **Primary bar: both, as one conjunctive test.** D2 must beat the stronger of clause MaxSim and B5 on R@2, with the paired-bootstrap 95% interval excluding 0. The two comparisons answer different questions:
  - D2 > clause MaxSim shows the hub adds something beyond plain multi-vector matching.
  - D2 > B5 shows the verified label→doc store adds something beyond lexical use of the same resolver output.
  - Pass only one and the E0 claim reduces to that baseline.
- **Failure rule:** D2 ≤ max(clause MaxSim, B5), or D2-shuffled within 2 points of D2.
- **Add an oracle-resolver arm.** Use the aligned synonym map (from the original vs synonym doc alignment) as a perfect resolver, and also report resolver top-1 accuracy. Together these split D2's result into "resolver error" and "store value". Without them a failure can't be diagnosed.
- **Freeze one primary encoder** (MiniLM) for the resolver and all dense arms. Pre-register bge-small as a secondary replication only, so there is no choosing the better encoder afterwards.
- **Rename the claim.** At 46 docs nothing tests the single-vector bound. Call this "meaning under the LIMIT structure", not "beyond the limit".
- **Cut the 50k secondary from this run, or keep it labelled and exploratory.** The style mismatch you flagged lets any arm tell relevant docs from distractors by their wording. I also don't know whether full-LIMIT distractors contain the query attributes in their original wording. If they do, BM25 there is confounded.
- **Keep A1 and D2-shuffled.** Both are cheap sanity checks.
- **No LLM-written prose tier.** It breaks the "no generated data" constraint, and nothing in this run's verdict depends on it.

**Strongest objection to my reply**
D2's resolver is just the encoder doing nearest-label search over a small, closed label set taken from 46 docs. A D2 win could come from that closed world (few candidate labels, so mistakes are rare) rather than from E0. That advantage would vanish in an open vocabulary at 50k-doc scale. So even a clean pass shows only that a small closed vocabulary helps. It does not show that verified claim structure helps in general, and the capacity-plus-meaning claim stays untested.

### neon2

DISAGREEMENT: Opus makes 46-doc synonym-LIMIT vs resolver-expanded BM25 (B5) the decisive test, but beating token-BM25 on template phrases only reflects exact-phrase matching while hiding that nearest-label D2 collapses into Clause MaxSim.

**2. Moin’s checks (all accepted)**
- Check 4: Fair—"proved" overstated Weller et al.’s top-k representability bound as a BEIR recall ceiling; only inheritance stands.
- Check 5: Fair—our BM25 drifts both ways (high on LIMIT, low on BEIR), which still undermines BM25 comparisons until calibrated.
- Check 6: Fair—0.416 vs 0.411 is statistically tied, still leaving answer-first unshown over simple overlap.

**3. Critique of Moin’s draft plan**
The draft has a mathematical collapse: when the registry is the corpus’s parsed item strings and the resolver picks the encoder’s nearest label `L*`, the documents containing `L*` are algebraically the exact documents achieving the highest Clause MaxSim score (barring ties). D2 and Clause MaxSim will rank identically, and phrase-exact B5 will tie both.
- **Primary bar:** Require **both** D2 > Clause MaxSim and D2 > B5 (95% CI > 0) with the same encoder and parser, plus beating Dense `bge-small`. Requiring only D2 > B5 is too weak: token-BM25 splits multi-word synonyms ("Short-tailed wallabies") and suffers partial-token collisions.
- **Cut:** `D2-shuffled` (trivial sanity check) and the partial 50k synonym-map projection (unmapped distractors create a fatal style leak).
- **Change/Add (one CPU run):** Calibrate BM25 to published numbers and include phrase-exact B5. Keep both MiniLM and `bge-small` across Dense, MaxSim, B5, and D2. Pre-register a D2–MaxSim tie as an accuracy failure; to separate E0 from MaxSim, test either a distinct verification/reranking step (equally given to B5/MaxSim) or deduplicated storage/latency at 50k scale, plus frozen paraphrased queries breaking `"Who likes X?"`.

**4. Strongest objection to my reply**
Single-attribute `"Who likes X?"` is the exact query shape where symbolic set lookup degenerates into Clause MaxSim; judging DMP here ignores where an E0 claim store could genuinely beat MaxSim—conjunctive/negated queries (`"X and not Y"`) and deduplicated index compression at scale.

### opus3

**(1) Reading:**
"On synonyms the E0 gate adds nothing, because the resolver alone limits performance (27% top-1; oracle 0.999). D2's only real gain is on composed negation, and it is small."

**(2) Next experiment to pre-register: a resolver-only intervention.**
- Keep D2, the registry, S and the splits fixed. Swap in one stronger resolver chosen in advance, for example a cross-encoder that scores each query against the registry labels.
- Pre-register three bars:
  - (a) Resolver top-1 rises by at least an amount you fix in advance.
  - (b) D2 R@2 on S rises roughly in step with it.
  - (c) D2 beats MaxSim on S. This is the first time M2 could actually be tested, because D2 and MaxSim only diverge when the resolver's top-1 differs from MaxSim's ranking.
- Re-run C-not on a freshly generated composed set to check the +0.036.
- Report the failed shuffled-control bar as written, with the D2 ≥ 0.55 assumption stated. Don't redefine it after the fact.

**(3) Strongest objection:**
The C-not gain may say nothing about the gate. MaxSim(m(X) − m(Y)) may be a weak negation baseline, and C is synthetic, uses fixed templates, and has exactly one relevant document per query. That makes a +0.036 gain easy to get from how the scoring handles "not Y" rather than from resolving labels. bge reproducing it rules out a quirk of MiniLM, not a quirk of how the benchmark was built. You need a stronger negation baseline that has no gate (for example, excluding Y's hard set directly) before crediting D2.

### neon3

(1) "D2 collapses to MaxSim on positive and conjunctive queries; its only observed gain is hard exclusion on negation, capped by 27.3% resolution."

(2) **Next pre-registered experiment:** Re-run C-not (MiniLM and bge-small) comparing D2 against tuned MaxSim negation baselines—`m(X) - λ·m(Y)` and `m(Y) > τ` exclusion, with λ and τ tuned on a held-out split—requiring D2 to beat the best tuned baseline (95% CI > 0) on both encoders. Because M3-not (+0.036 / +0.042) is the sole win over MaxSim, this directly tests whether hard-set exclusion is genuine or only beat unweighted `m(X)-m(Y)`.

(3) **Strongest objection:** Treating S and C-and as a verdict on D2 assumes the resolver must reuse MaxSim's bi-encoder. Identical top-2 rankings (0/1,000 differences) are expected when both rely on the same embedding similarity; a decoupled, stronger resolver could tap D2-oracle's 0.999 ceiling while MaxSim remains near 0.303. Conversely, even the C-not gain may vanish once MaxSim negation is tuned.
