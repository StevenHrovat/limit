# Run 9 pre-registration: meaning under the LIMIT structure (LIMIT-small-synonyms), E0 + resolver

Written and committed **before any run 9 retrieval measurement** (no number of any arm on any run 9 query set exists yet). Date 2026-12-10
(Europe/Berlin). Council round 4 (Moin, Claude Opus 5.5, Gemini 4 Neon; record `docs/council/2026-12-10-round4-limit.md`) shaped this plan;
the choices are Moin's [I].

## Why
Open step O1 of section 6 ("the decisive test for the vBox identity check and for the clause layer") was blocked because the paper's synonym
set seemed unavailable. It is public: Hugging Face `orionweller/LIMIT-small-synonyms`, revision `40a016fc90bda0006e608aee5ddd37bab0907d0a`
(cc-by-4.0). Card: "same structure as LIMIT-small, but with entities in the corpus replaced by their synonyms. The queries remain exactly the same."
Every exact-string arm (A1, the identity check, BM25) should collapse on it. The question: does the DMP design (verified label store E0 plus
an encoder that resolves the query to a stored label) keep working when the words change, and does the E0 store add anything over plain
clause matching with the same encoder?

**Claim name (Opus, accepted):** this run tests *meaning under the LIMIT structure*, not "beyond the embedding limit". At 46 documents nothing
tests the single-vector capacity bound; R@2 is the only informative cut-off (random R@2 about 0.04; R@100 is 1 for every arm).

## What was seen before writing this (data only, no retrieval)
* SHA-256 of the files: corpus `f1cdde42fb08c66a5a0744438787f8feb5d403db73bee3e4223d4ceaf644e5a6`, queries `c763400083fc83377f93707a6c4e3b92ff1ad8bc61d95b201b904b95ed717b4d`, qrels `75a4e9978a52abfce43c263f9611bfcb29ec8461236d9bd6735df4561eb7bf0f` (amendment 1, before any measurement: the first commit had mistyped abbreviations of these hashes). Queries and qrels are, after JSON
  parsing, identical to `data/limit-small` (format differs only). Document IDs and order are the same.
* Seven synonym documents appeared in a web-search snippet. An alignment of original and synonym documents (same item position) gives a
  one-to-one map: 1,066 original attributes -> 1,066 synonym strings, never the same string, never shared; 999 of the 1,000 query attributes
  are covered; 2 documents (Herminia Caranto, Cristy Walford) do not align (46 vs 45 items: one synonym contains ", " or " and ").
* The map covers 57.2 % of the item slots of full LIMIT. A 50k projection was therefore **cut** (both council members: the unmapped distractor
  items would make relevant documents differ in style). It stays an open step.

## Sets (all evaluated once)
* **S (primary):** LIMIT-small-synonyms, the published 1,000 queries and qrels.
* **O (paired control):** original LIMIT-small (`data/limit-small`), same arms.
* **T (secondary, our construction, query rewording):** the S corpus and qrels with each query "Who likes X?" rewritten by four fixed templates
  written now: "Which people like X?", "Who is a fan of X?", "Who enjoys X?", "Name the people who are into X." Query i uses template i mod 4.
  Template rewriting, not natural paraphrase; labelled as such.
* **C (secondary, our construction, composition):** on the S corpus, queries built from the original qrels (docs(X) = the 2 relevant docs of
  "Who likes X?"), attributes containing " and " or " not " excluded, deterministic with seed 9:
  * C-and: 500 pairs X != Y with |docs(X) ∩ docs(Y)| = 1; text "Who likes X and Y?"; relevant = that one document.
  * C-not: 500 pairs with |docs(X) ∩ docs(Y)| = 1; text "Who likes X but not Y?"; relevant = docs(X) \ docs(Y) (one document).
  Distinct pairs inside each subset; the generator is committed with the runner and its output hash is reported.

## Corpus reading
* **Grammar items (primary):** run 2's document grammar `dmp_layered.e0.parse_doc` ("<DOC> likes a, b, ... and z."). An item is a byte span;
  a tail the grammar cannot split is an OPEN span (kept as text for MaxSim, never a verified label).
* **Generic clauses (secondary, template-free):** `dmp_layered.text.clauses` (split at , ; . and a leading "and "), as in run 1.
* Registry = the distinct item strings of the corpus being searched (exact, whitespace-normalised). It is **never** built from LIMIT's
  attribute list or the queries (that would be the query vocabulary). E0 unit = "DOC holds LABEL", verified byte-exact against the document.

## Encoders
* **Primary:** `sentence-transformers/all-MiniLM-L6-v2` (as in runs 1-8), normalised vectors, cosine.
* **Secondary replication only:** `BAAI/bge-small-en-v1.5`, queries prefixed with its documented instruction
  "Represent this sentence for searching relevant passages: ", documents and labels without prefix. No choosing of the better encoder afterwards:
  bars are judged on MiniLM; bge numbers are reported next to them.

## Arms (each with encoder E in {MiniLM, bge} where it uses one)
| Arm | What |
|---|---|
| BM25 | ours (k1 0.9, b 0.4), whole query text vs whole document |
| Dense-E | whole query vs whole document, one vector each |
| MaxSim-E | score(d) = max over d's items (grammar items + OPEN spans) of cos(q, item); q = whole query text. The "plain clause" causal ablation (Neon) |
| A1 exact | the attribute X (regex "Who likes (.+)\?") must equal a registry label (case-insensitive, run 2 alias rules); docs holding it first, rest in corpus order |
| B5-E | BM25 with the query text extended by the resolver's top-1 label text (Opus's key control: same resolver, lexical store) |
| **D2-E** | resolver: top-1 registry label by cos(q, label); hard set H = verified docs of that label; ranking = H first, then the rest; inside H and in the rest, MaxSim-E order; ties by corpus order |
| D2-oracle | as D2 but the resolver is the alignment map of the published data (X -> its synonym string); diagnostic: value of the store given perfect resolution |
| D2-shuffled | as D2-MiniLM but the label -> document-set map permuted (seed 9); sanity |
| *-generic | MaxSim-MiniLM and D2-MiniLM with generic clauses instead of grammar items (template dependence) |

**On C**, the parse "Who likes (.+) and (.+)\?" / "Who likes (.+) but not (.+)\?" is given to every parsed arm alike; each part is rendered as
"Who likes P?" and encoded. MaxSim-E (parsed): and = m(X) + m(Y), not = m(X) - m(Y), m = MaxSim score. D2-E: resolve X and Y separately;
H = docs(L_X) ∩ docs(L_Y) (and) or docs(L_X) \ docs(L_Y) (not); H first, then the rest, both in parsed-MaxSim order. B5-E: whole text + both labels
(for not, only L_X's label is added). Dense, BM25: whole text. A1 is not run on C and T.

**An identity stated in advance (Neon):** on S, O and T, if the top-1 label is unique to its documents' maximal score, D2 ranks H exactly where
MaxSim ranks its top group, so D2 and MaxSim-E are expected to be equal except for ties and for labels whose documents differ. The run reports
how many queries rank differently.

## Metrics and statistics
Recall@2 (primary on S, O, T), Recall@1 (primary on C, one relevant doc each), Recall@10 reported. Paired bootstrap over queries, 10,000
resamples, seed 9, 95 % interval of differences. Diagnostics (use qrels, no bar): resolver top-1 accuracy (the label's verified doc set equals
the relevant set; on C both parts right), share of queries where D2 and MaxSim rankings differ in the top 2.

## Bars (MiniLM; strict; "beats" = point estimate higher AND the paired 95 % interval of the difference excludes 0)
* **M1 (meaning survives synonyms, primary):** on S, D2 R@2 beats max(BM25, Dense-MiniLM).
* **M2 (E0 adds over plain clause matching and over a lexical store, primary; Opus and Neon):** on S, D2 R@2 beats max(MaxSim-MiniLM, B5-MiniLM).
* **M3 (composition, secondary):** on C-and and on C-not separately, D2 R@1 beats max(MaxSim parsed, B5, Dense, BM25).
* **M4 (query rewording, secondary):** on T, D2 R@2 beats max(BM25, Dense-MiniLM).
* **Sanity:** A1 R@2 <= 0.05 on S and >= 0.99 on O; D2-shuffled R@2 at least 0.5 below D2 on S (else the store is not doing the work).
* **Failure rules (fixed now):** M2 fails -> "on single-attribute queries E0 reduces to clause MaxSim / to its resolver"; M1 fails -> the design does
  not survive synonyms with this encoder; D2-oracle close to 1 and D2 low -> the loss is the resolver, not the store.

## Predictions (written before running)
* BM25 and A1 on S: near 0 (paper: BM25 "drops more than 89%"). BM25 on O about 0.99.
* Dense-MiniLM on S: low (below 0.3) and below its O score. MaxSim and D2 on S: well above Dense, but far below O; my guess 0.5-0.8,
  limited by world-knowledge synonyms ("Chess" -> "Chaturanga") the encoder does not know.
* **M2 fails**: D2 ties MaxSim (identity above); B5 close to D2. M1 passes. M3: C-and tie with parsed MaxSim (fail); C-not: D2 may win
  (hard set difference vs soft subtraction), 50/50. M4: passes, with a smaller margin than S. D2-oracle near 1.0 (minus the 2 unaligned docs).
* bge replicates the ordering of arms; its absolute numbers may be higher.

## Cost and housekeeping
CPU only, 46 documents; bge-small (about 130 MB) is downloaded once into the Hugging Face cache. Data under `cache/limit-small-synonyms/`
(not committed; cc-by-4.0, attribution to Weller et al.). Each set is run once with `code/run9_synonyms.py test`; the runner refuses to run unless this
file is committed.
