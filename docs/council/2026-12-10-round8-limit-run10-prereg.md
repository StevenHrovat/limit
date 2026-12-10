# Round 8 (2026-12-10): LIMIT run 10 pre-registration (Moin, Opus, Neon)

Repo: https://github.com/StevenHrovat/limit (branch `run10-prereg`; file `docs/run10-preregistration.md`). One call per member (the brief carried the full v1 draft); no health or private details in the brief.
Tags used by the members: [checked in the file below], [your judgement], recalled. Both ended with "Strongest objection to my own answer".

## Outcome
- Leakage measure (Moin, computed): the synonyms were made by **Gemini 2.5 Pro** (paper, Section 5.2: scientific names, similar meanings, hypernyms if necessary; footnote 9: not all lexical overlap removed). The exact prompt is **not stated**; the google-deepmind/limit repo has no synonym code or data; the HF card gives no method. OEWN 2025 links **23.5 %** of the 1,066 renamings by synonym or direct relation (strict), **27.4 %** incl. 2-step; relaxed 30.8 % / 38.7 %; shuffled null about 0.1 %.
- Both members: XE (cross-encoder) was handicapped because it never abstains while JN falls back to the tuned baseline. Applied: XE-abs (fixed 0.75, untuned) and JN-f (forced) added; P2 split into P2a/P2b.
- Both members: on U the OEWN arm is almost silent (U is by construction OEWN-unlinked), so P3 on U cannot test OEWN's gain. Applied: P3 moved to all 1,000 queries; U split into Uc/Um. Moin then built it: of 276 U queries only **10** are Uc, 266 Um, so U is almost entirely "OEWN is blind"; the preregistration says plainly that the run cannot separate OEWN knowledge from knowledge shared with Gemini.
- Opus: power on U (n = 276), the 8-hour compute cap, token ids for p_yes, Wilson interval of the 24-item self-check, declare the design leak (lookup rules developed on all 1,066 pairs). Applied.
- Neon: Z4's set-logic simulation left out the SN fallback; cluster bootstrap over documents; judge ties; hypernym mismatch (LIMIT uses hypernyms, the judge/near-miss rule rejects them). Applied (Z4a/Z4b, cluster-bootstrap sensitivity, tie rule, declared).
- Not applied (both members warned against it in their own objection): calibrating abstain thresholds for XE or the judge on `tune.jsonl`. Not applied: averaging judge directions (cost); a bigger eval set (would spend reserved seed 12).

## Verbatim one-liners
- Opus: "XE is unfairly handicapped. In JN, an unconfident attribute falls back to the SN order, so abstaining costs nothing. XE never abstains, so every wrong top-1 pushes a hard set above the right document [checked in the file below; the consequence is my judgement]."
- Opus (strongest objection to own answer): "Abstaining is the very thing Steven's design adds. Giving XE a tuned abstain threshold, while JN's thresholds stay untuned, turns XE into an ablation of JN rather than Opus's proposal as stated, and it gives XE the advantage of tuning."
- Neon: "XE is unfairly handicapped: JN, J0, and N0 abstain into the tuned SN fallback, whereas XE never abstains [checked in the file below], confounding P2 with abstention [your judgement]."
- Neon (strongest objection to own answer): "Calibrating abstain thresholds for XE and the judge on a 300-pair tune set (68 in U [checked in the file below]) sharing items with eval risks overfitting and gives up the draft's cleanest virtue, zero-tuned simplicity for resolver arms [your judgement]."

## Disagreements recorded
- Neither disagreed with the other on substance. Both asked for XE to abstain; both then named tuning that threshold as their own best counter-argument; Moin used a fixed, untuned 0.75 for XE-abs.
- Opus would test P3 on all queries or drop it; Neon would keep P3 on U as a precision/safety check. Moin: P3 on all queries (primary) and on U as a reported safety check.
- Neon suggested averaging p_yes over both directions and calibrating thresholds on `tune.jsonl`; Opus only asked for token ids and the interval. Moin: not adopted, stated as limits.

## Checks by Moin
- Opus's "about 94 covered-but-unlinked pairs" is right (386 both-in-OEWN minus 292 linked). Neon's "72.4 % of eval dropped from U": eval U is 276 of 1,000 (72.4 % in L), right.
- Neon's Z4 point is right: my simulation used random order for the rest, while the real SHUF arm falls back to the SN order, which carries signal. Z4 is now split (Z4a: set-logic pipeline check, random fallback, mean 0.022 / max 0.029; Z4b: SHUF below SN, reported, not a defect trigger).
- Neon's "52.4 % of items vs 27.6 % of pairs": 559 / 1,066 = 52.4 % (relaxed not linked per item pair); 276/1000 = 27.6 % of queries in U. Both consistent with the files.
- Nothing was scored in this round; no arm has any run 10 number.

## Full answers
### Brief
(The brief is the file `round8/brief1.md` in the council repo; it contained the context, the leakage numbers, the four questions and the v1 draft.)

### Opus (call 1, verbatim)

Critique of the run 10 pre-registration (Opus, round 8)

(1) Arms and P1-P3

XE is unfairly handicapped. In JN, an unconfident attribute falls back to the SN order, so abstaining costs nothing. XE never abstains, so every wrong top-1 pushes a hard set above the right document [checked in the file below; the consequence is my judgement]. P2 therefore compares "can abstain" with "cannot", not two resolvers. Change: add an XE arm that abstains below a score threshold, with that threshold tuned on tune.jsonl, just as SN's settings are. Or add a JN variant that is forced to pick top-1. Compare like with like.

P3 is nearly settled by how U is built. U means OEWN links neither renaming. On U, core hits are therefore rare by design, so JN reduces to J0 plus a few extra pool entries [your judgement]. Your own prediction already says "not on U". Change: test P3 on all 1,000 queries, or drop it from the primaries and use Bonferroni over two comparisons.

Power: n = 276 with a binary R@1. Suppose 20 % of queries are discordant between two arms. The 98.3 % interval half-width is then about ±0.065 (rough arithmetic) [your judgement]. So "tie" (the whole interval within ±0.03) cannot happen. Say so, and state the smallest effect the test can detect.

(2) U/L stratification

The direction is right, but U mixes two different cases [your judgement]:
- "OEWN knows both phrases and links them to nothing": about 94 pairs under strict lookup (386 covered, 292 linked) [checked in the file below].
- "OEWN lacks a phrase": rare words and scientific names.
Report these as two sub-strata. Also note a small design leak: the relaxed head-word lookup and the form rules were developed on all 1,066 renamings, including the eval pairs, and that same lookup now drives JN [checked in the file below]. It is not tuning on scores, but declare it.

(3) Sanity bars and stop rules

Z2 and Z4 are honest because they come from set logic [checked in the file below]. Z3 is trivial for JN, since a verbatim label is a core hit. It only really tests J0 and XE, so say that.

The 8-hour stop rule may trigger. Two judge arms × up to 10 candidates × 2 parts × 2 corpora × 1,000 queries comes to about 80k calls. At 0.3-1 s each on CPU, that is 7-22 hours [your judgement]. Change: pre-register caching by distinct (attribute, label) pair, reuse of the few-shot prefix, and the projection formula.

(4) Judge

Fixed thresholds on an uncalibrated 1.5B model are defensible only because they are fixed. Small instruct models often lean towards "Yes" (recalled, general experience). Two concrete changes:
- Name the exact token ids behind p_yes ("Yes" versus " Yes").
- Report the self-check result with its Wilson interval. 20/24 has a lower bound of about 0.64 [your judgement].

Also report the judge's p_yes distribution on tune.jsonl, as a diagnostic only. And record that the judge-item authors had seen the run 9 S data.

Strongest objection to my own answer: Abstaining is the very thing Steven's design adds. Giving XE a tuned abstain threshold, while JN's thresholds stay untuned, turns XE into an ablation of JN rather than Opus's proposal as stated, and it gives XE the advantage of tuning. Moving P3 to all queries also brings back exactly the OEWN leakage the U stratum was built to exclude. And the power complaint argues for more data, which a pre-registered fixed set cannot get without spending reserved seed 12.

### Neon (call 1, verbatim)

1. Arms and P1-P3. XE is unfairly handicapped: JN, J0, and N0 abstain into the tuned SN fallback, whereas XE never abstains [checked in the file below], confounding P2 with abstention [your judgement]. Also, because U excludes all relaxed OEWN links [checked in the file below], OEWN cannot produce true core hits in U; P3 on U tests only near-miss guardrails versus false core hits, not positive recall [your judgement]. Changes: add a tune.jsonl abstain threshold with SN fallback for XE, reframe P3 on U as a precision/safety check, and report J0 versus SN [your judgement].

2. U/L stratification. Stratifying by relaxed OEWN linkage rightly blocks lexicon-LLM overlap from posing as general semantics [your judgement]. Yet U (n=276) drops 72.4% of eval [checked in the file below] and concentrates harder, OEWN-invisible phrases, while query-level paired bootstrapping ignores correlation from shared documents and repeated attributes across the 46 documents and 1,066 items [checked in the file below], [your judgement]. Changes: pair U R@1 with item-level unlinked resolver accuracy (52.4% of items versus 27.6% of pairs [checked in the file below]) and cluster-bootstrap over attributes or documents [your judgement].

3. Sanity bars, stop rules, and leakage. Stop rules are disciplined and eval.jsonl is unscored [checked in the file below], but tune.jsonl shares documents and renamings with eval.jsonl, and the relaxed OEWN rules followed the full-vocabulary leakage audit [checked in the file below], adding mild design leakage [your judgement]. Also, Z4's simulation omitted SN fallback when H is empty, and judge probability ties lack a tie-breaker [checked in the file below]. Changes: re-simulate Z4 with SN fallback, break judge ties by MiniLM cosine, and cache unique (X, label) judge calls so the 8-hour CPU cap stays achievable [your judgement].

4. Judge design. Small instruction-tuned models often give overconfident, poorly calibrated two-token Yes/No softmax scores (recalled), making fixed 0.75/0.90 cutoffs brittle [your judgement]. Worse, LIMIT uses hypernyms as valid renamings while OEWN near-misses and the self-check reject them [checked in the file below], and 24 author-written pairs leave wide uncertainty without testing 0.90 [your judgement]. Changes: average p_yes(A,B) and p_yes(B,A), calibrate thresholds on tune.jsonl or test 0.90 on near-misses in a larger check, and flag the hypernym mismatch [your judgement].

Strongest objection to my own answer: Calibrating abstain thresholds for XE and the judge on a 300-pair tune set (68 in U [checked in the file below]) sharing items with eval risks overfitting and gives up the draft's cleanest virtue, zero-tuned simplicity for resolver arms [your judgement]. For a rapid closing diagnostic, fixed cutoffs and a standard top-1 cross-encoder may be more honest than extra tuning [your judgement].
