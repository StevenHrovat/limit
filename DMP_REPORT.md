# DMP-layered retrieval on LIMIT: an honest first test

Branch `dmp-layered` of StevenHrovat/limit (fork of google-deepmind/limit). Experimental; nothing here has been sent upstream.
Date: 2026-12-09 (Europe/Berlin). House rule: DMP {+AI}. Every claim below is checked or marked; open steps are named.

**Short verdict** (details in section 5): **The full layered design loses on LIMIT, and most of what wins is not specific to DMP.** With the layer-A door as
designed, DMP-ETM reaches Recall@2/10/100 = 0.828 / 0.840 / 0.840, which is below BM25 (0.928 / 0.946 / 0.965). The
door itself is the cause: it keeps only 1,000 candidates from a 512-real single vector, and that cuts recall at 0.84. With
the GG content channels the same design falls to 0.708 / 0.720 / 0.720. Without the door, the design reaches 0.999 / 0.999 /
0.999. Almost all of that comes from the lexical vBox identity check: the check alone, with no vectors at all, gives
0.997 / 1.000 / 1.000. The non-lexical result worth following up is the clause-level multi-vector layer (the "vIIs" as I
operationalised them). At 2,819 floats per document it reaches 0.961 / 0.967 / 0.970, which beats a real small ColBERT at
11,224 floats per document (0.750 / 0.901 / 0.950). It is helped, though, by LIMIT's comma-list structure.

**Update (2026-12-09, later): section 8** tests Steven's hub-and-spoke vETM (root E0, parallel spokes, .CLM) against the pre-registration in `docs/vETM-preregistration.md`. It removes the failure of the chained design. It also reaches 1.000 on both datasets with exact structure, which says little about DMP. See section 8 before quoting any number from it.

**Update (2026-12-10): section 15** runs the decisive test O1 on the published synonym set (`orionweller/LIMIT-small-synonyms`). Exact arms collapse (BM25 0.992 -> 0.108 R@2); E0 + resolver keeps 0.303 but is identical to clause matching on every single-attribute question; the loss is the resolver (0.999 with the right label). Only "X but not Y" questions show a small gain for the stored sets.

**Update (2026-12-10): section 16** records run 10 (OEWN neighbourhoods, judge, abstain). Everything is built and pre-registered, but the run stopped at sanity bar Z1: the few-shot judge scored 19/24 (Qwen2.5-1.5B) and 7/24 (SmolLM2-1.7B) on its 24-item self-check, bar 20/24. No arm was scored.

**Update (2026-12-10): section 17** records run 11, rotation-vII as a route of why-links (phase yes/no, modulus decay). Pre-registered (v3, frozen `cf5be78`), council-checked, run once: R@1 0.330 on all eval queries vs N0 0.262 (+0.068 [0.050, 0.087]) and SN 0.226; all of the gain is on L (OEWN-linked); on U it ties N0 (0.145). The signed no-link (phase π) changes rankings and adds +0.020; commitment ticks did no work.

## 1. What the paper says (checked against arXiv 2508.21038, HTML v2)

Weller, Boratko, Naim, Lee, "On the Theoretical Limitations of Embedding-Based Retrieval". With one embedding vector of
dimension d per query and per document, the number of top-k document sets that some query can return is limited by d.
The current version proves this with a margin-based argument; Appendix D keeps the sign-rank proof of the first version and
notes that it gives a weaker requirement on d (no margin). LIMIT turns this into "Who likes X?" queries over 50,000 documents
(46 of them relevant, 2 relevant documents per query); LIMIT-small keeps only the 46. The paper reports (Table 5, full
LIMIT, Recall@2/10/100) BM25 85.7 / 90.4 / 93.6 and GTE-ModernColBERT 23.1 / 34.6 / 54.8, with single-vector models far
lower. It also builds a synonym version of LIMIT-small on which BM25 "drops more than 89%" (section 5.3). That synonym
version is not in this repository.

## 2. Glossary: Steven's definitions, quoted with sources, and where we had to interpret

Sources were read at these commits: gravity `d8c82fe7`, dmp `4400cce8`, im `d8c63518` (fresh clones, 2026-12-09); the
private repos adhara, cm-work, claude-internal and universal-simulation were also searched. `gh search code --owner
StevenHrovat` was run for vII, vBox, transcoder, hyperlayer and hyper-layering.

| Term | Steven's definition (quoted) | Source | Status in this experiment |
|---|---|---|---|
| **vBox** | "For a theory T and sentences H, X, the vBox VBox(T, H, X) is the statement T ∪ {H} ⊢ X. We call H the box's named open step." / "The box never certifies H; it keeps H on the label." Memory note: "the support system for a vacuous proof". | gravity `docs/guid-v9/guid-v9-vbox.tex` l. 93-97; `docs/vbox/README.md` l. 6-7 | Definition is Steven's. **Applying it to retrieval is my interpretation**: every returned document is a vBox with X = "d answers q", T = d's stored clauses, H = the open step still needed (None when one clause of d contains every content token of q; otherwise "semantic match, mass m"). Closed boxes rank first. An open box with mass 0 is treated as collapsed (vacuous) and dropped. |
| **ETM** (Existence Turing Machine) | "One running system, the ETM, runs every computation: given a program and an input it runs, and it reaches balance exactly when the program halts". A running system is states X, `step : X → X`, `fac : X → [0,1]` ("the encoder factor of the boundary the next step crosses"), `mass ≥ 0`, and the ledger law `mass (step x) ≤ e^δ · fac x · mass x`. "A ledger is the full record of a run: the list of factors paid and the list of amounts carried, step by step." | gravity `docs/unified/ETM.md` l. 72-80, 103-110, 57 | The running-system shape is Steven's. **Using it as the top-level retrieval pipeline is my interpretation**: state = (layer, candidates, masses), root mass 1 per document, one step per layer, factor in [0,1], mass' = fac · mass (floor δ = 0), halt after the last layer; each query's ledger is recorded. The ETM's universality over Kleene codes plays no role here. |
| **IM** | "IM is the machine- and audit-readable intermediary medium in which every CMOS system talks through Milky Way". "A second reading of the letters: Identity Multiplication ... the arsenal's rotation API ... is multiplication by a number on the unit circle, which keeps the norm and moves only the phase, so what is carried keeps its identity across every step." | dmp `04-im.md` l. 3; im `README.md` l. 11-13 | IM is a message medium in Steven's text, **not an embedding engine**. The brief asks for "an embedding engine as custom IM per layer"; **my interpretation** takes the Identity Multiplication reading: layer A's IM is a unit-circle phase code (each token = a vector of unit-modulus complex numbers; a text = idf-weighted sum). Layer B's IM gives each clause its own unit-norm vector (small sentence encoder + PCA). Both keep unit norm, checked at every boundary. |
| **MW** (Milky Way) | "Milky Way, the universal I/O layer". "Milky Way is the one door into CMOS, out of it and between its parts ... It speaks IM ..., checks every message". | dmp `05-milky-way.md` l. 1-3 | Steven's. |
| **MW transcoder** | **Not defined anywhere I searched** (no hit for "transcod" in any of the eight repos, nor in GitHub code search). | none | **My interpretation**: the door between two layers. It re-encodes the query in the next layer's IM, computes each candidate's encoder factor fac = clip(c, 0, 1)² from the reflection coefficient c (gravity `docs/unified/ENCODER.md` l. 50-52: "c = <psi, psi'> / ||psi||^2"; 1 − fac is the Szegő remainder 1 − abs(c)², same file l. 59), passes mass' = fac · mass, and checks every message (unit norms, fac in [0,1], ledger law), raising on violation. |
| **vII / vIIs** | **Not defined anywhere I searched.** Case-sensitive search for `vII`, `vIIs`, `v-II` gave no hit; case-insensitive hits are all the Roman numeral VII (Part VII, BSD). | none | **My interpretation, the weakest link of this report**: a vII is one stored identity vector per item (clause) of a document, a "per-item identity instance". This makes the vII layer a clause-level multi-vector representation. Steven should replace this with his intended meaning. **Update 2026-12-10: Steven has now defined the vII (rotation core; phase linked to one label; meaning step = hierarchical order of the query's meaning net); see `docs/vII-definition-v1.md`, the earlier reading in this cell stays as history. ** |
| **Hyper-layering / GRH transcode** | **Not defined anywhere I searched** (no hit for "hyper-layer", "hyperlayer", "layering" in this sense, or "GRH transcode"). Nearest text: the D6 Outlook reads "fast weights and hypernetworks as DMP-native" and names "vector-symbolic (hyperdimensional) architectures" as a known neighbour of the meta layer [reading]; GRH-LENS §6 states "the general encoder" on the Riemann sphere. | gravity `docs/paper/D6/draft/11-outlook-settling-machine.md` l. 32-40; `docs/unified/GRH-LENS.md` l. 255 | **My interpretation**: hyper-layering = a stack of layers, each with its own IM, joined by MW transcoders, run as one ETM. Layer A's phase code is a vector-symbolic (FHRR-style) code, which is the closest thing in the text. Nothing GRH-specific is implemented; the encoder's reflection coefficient and factor are the only GRH-lens elements used. |

**Added on Steven's request (2026-12-09, 12:28): interfaces must follow the narrow "GG channel" / vAPI specs.**

| Term | Steven's definition (quoted) | Source | Status in this experiment |
|---|---|---|---|
| **GG** | "the verified protocol between clusters of systems" (glossary row, "used only in the Outlook"). Outlook: Milky Way "checks twice, by hash and TTL, that the IM is correct and a valid act, and only then sends it out as GG"; "an upper bound, set externally, on the rate of valid GG tokens". Origin: "I designed a protocol for linking CMOS clusters, I called it GG." | gravity `docs/paper/D6/draft/01-part-I-dmp.md` l. 43; `docs/paper/D6/draft/11-outlook-settling-machine.md` l. 22-26; `docs/existence/existence.tex` l. 610 | Quoted. **The phrase "GG channel" does not occur in any repository searched, and no GG message schema exists there** (searched: `GG[ -]channel`, `\bGG\b`, in all eight repos). |
| **GG (Steven's clarification)** | "GG is just the content part of any external IM, so the thing that survived rotation (in binary just dropping the leading 0), so complex multiplication with another part." The binary case is in the repos: "rotating an `n`-bit word left is an exact doubling exactly when its leading bit is 0 (`rotl_eq_double_iff`)". | Steven, chat 2026-12-09 (relayed by Moin); im `arsenal/core/ArsenalCore/Toy.lean` l. 22-23 | Quoted. How it applies to real-valued embeddings is **my interpretation** (next row and section 3). |
| **vAPI** | "a vibe API: a card asserting its circle's closure as the next step" ... "a card with one open slot, `R136a1`; refuted by one failing step". "a card states one claim with one open slot, a named hypothesis `R136a1`, never an axiom ...; its box checks the claim at every step ...; and one failing step refutes it". Cards API: "one structure per concept"; "The slots are transparent ... Nothing is ever an axiom. The labels make the open steps and outside dependencies greppable." | gravity `docs/paper/D6/draft/01-part-I-dmp.md` l. 37; `docs/paper/D6/draft/00-abstract-introduction.md` l. 189-192; `docs/paper/D6/draft/02-part-II-machine.md` l. 223-245 | Quoted. |
| **IM wire contract** | "Changing a field, a tag or the algorithm is a contract change (C4) and a new IM version." | im `README.md` l. 27-28 | Quoted; used as the versioning rule. |
| **GG channel (as implemented)** | none in source | `code/dmp_layered/gg.py` | **My interpretation.** GG content (`GG_VERSION` 2): a code of 2m reals is read as m complex numbers; it is rotated until its leading component is real and positive, and that component's imaginary part (now 0) is dropped, so 2m - 1 reals cross the channel. Composition across a channel is complex multiplication with the other side's part, summed, as a modulus: c = abs(sum_k conj(q_k) d_k), which no rotation of either side changes (checked numerically). The raw path (`QUERY_CODE`, c = real dot product) is kept as an ablation. Every hand-over is one sealed `GGMessage` of a declared `Kind` (`QUERY_CODE`, `LEDGER`, `VBOX_SET`) with fixed field names, dtypes and ranks (`SCHEMA`), a SHA-256 digest and a TTL (doors left). Checked twice: at `seal` by the sender and at `Gate.receive` (version, kind, schema, digest, TTL). A new field means a new `GG_VERSION`. Every part carries a `VAPICard` (one claim, one named open slot, a check on every emitted message; a failing check raises `Refuted`). Each part has one command (`typing.Protocol`): `QueryEncoder.encode`, `Layer.step`, `Certifier.close`. `code/tests/test_gg.py` checks that wrong kind, expired TTL, forged payload, wrong dtype, extra field, unequal lengths and a false claim are all refused. The refactor did not change any ranking: LIMIT-small recalls are identical before and after. |

The vAPI cards in the pipeline and their named open slots (the hypotheses the part rests on and cannot check itself):

| Part (one command) | Claim checked on every message | Named open slot |
|---|---|---|
| `IM_A:PhaseIM.encode` | query code has unit norm | R136a1: tokens unseen in the corpus carry no evidence |
| `A:PhaseLayer.step` | fac in [0,1], mass' <= fac * mass | R136a1: the phase code keeps token identities apart (hash collisions negligible) |
| `IM_B:vII.encode` | query code has unit norm | the off-the-shelf encoder places a query near the clause it asks about |
| `B:MWTranscoder.step` | fac in [0,1], mass' <= fac * mass (floor 0) | fac = clip(c,0,1)^2 is the right transmission reading of the encoder at this door |
| `vBox.close` | no open box with mass <= 0 is passed on | R136a1: a clause containing every content token of q states that d answers q |

## 3. Design (`code/dmp_layered/`)

```
query ──IM_A (PhaseIM, D=256 complex = 512 reals, 1 vector/doc)──► layer A: fac_A = clip(c_A,0,1)^2, mass_A = fac_A·1
      ──door keeps the k_a = 1000 largest masses──► MW transcoder: re-encode q in IM_B, check norms
      ──IM_B (vIIs: 44 clause vectors/doc, MiniLM-L6 → PCA r)──► fac_B = clip(max_i <q, v_i>, 0, 1)^2, mass_B = fac_B·mass_A
      ──vBox: closed if one clause of d contains every content token of q, else open step named; collapsed dropped──►
      ranking: closed boxes by mass, then open boxes by mass; ledger recorded per query (ETM)
```

* `data.py` reads the repository's own `data/limit*/` jsonl files. The upstream repository has **no Python loader or metric
  code of its own**; it evaluates through MTEB (README). `metrics.py` therefore computes recall@k with `pytrec_eval`, which
  is what MTEB's retrieval evaluator uses. MTEB itself was **not** run (its pinned `w_limit` branch pulls a large GPU stack);
  that cross-check is an open step.
* `text.py`: one tokeniser (`[a-z0-9]+`, lower case) and one clause splitter (`, ; .` and a leading "and ") for every method.
  The splitter does not parse the LIMIT template; the first clause keeps "<name> likes <item>".
* "Content tokens" of a query: tokens seen in the corpus and present in at most half of the documents (fixed rule, corpus
  statistics only). For "Who likes Birch Trees?" that leaves {birch, trees}: "who" never occurs in the corpus, "likes" occurs
  in every document.
* Nothing is fitted on queries or qrels. PCA bases are fitted on corpus clauses (vIIs) or a seeded sample of corpus token
  vectors (ColBERT). All hyperparameters (D, r, k_a, BM25 k1 = 0.9 / b = 0.4) were fixed in `code/run_dmp_eval.py` before
  the first run and not changed after seeing results. One change after the first LIMIT-small run was a pure refactor
  (vectorising the transcoder); recalls were verified identical. One control (identity check only) was added after the first
  LIMIT-small run and before the full LIMIT run, to show how much of the result is lexical.

Baselines in the same harness: BM25; single-vector dense `sentence-transformers/all-MiniLM-L6-v2` (d = 384); PhaseIM alone
as a single vector at 128 to 8192 reals (a lexical single vector, to show scaling with d); ColBERT-style exhaustive MaxSim
with the real checkpoint `answerdotai/answerai-colbert-small-v1` (96-dim, pylate), also PCA-reduced to 16 and 32 dims;
clause-level multi-vector MaxSim (the vII layer alone); and the control "vBox identity check only".

## 4. Results

All runs use CPU only, with fixed seeds and hyperparameters fixed before the first run. Wall times were measured on a shared,
heavily loaded 8-core box and are indicative only. "mult-adds / query" counts real multiply-adds for exhaustive scoring
(ColBERT counts 32 query tokens). A GG-channel complex product costs about 4 real multiply-adds per complex number, and
that is **not** reflected in the column. The "ints" are BM25 postings or the clause token ids the vBox identity check
reads. The vII budget counts every clause of every document, with no cross-document deduplication.

#### limit (50000 documents, 1000 queries)

| Method | R@2 | R@10 | R@100 |
|---|---|---|---|
| BM25 (k1=0.9, b=0.4) | 0.928 | 0.946 | 0.965 |
| Dense single vector (all-MiniLM-L6-v2, d=384) | 0.001 | 0.006 | 0.029 |
| PhaseIM single vector (D=64 complex = 128 reals) | 0.019 | 0.044 | 0.135 |
| PhaseIM single vector (D=256 complex = 512 reals) | 0.273 | 0.425 | 0.641 |
| PhaseIM single vector (D=1024 complex = 2048 reals) | 0.847 | 0.931 | 0.940 |
| PhaseIM single vector (D=4096 complex = 8192 reals) | 0.857 | 0.931 | 0.940 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=16) | 0.011 | 0.031 | 0.122 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=32) | 0.038 | 0.093 | 0.293 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=96) | 0.750 | 0.901 | 0.950 |
| Clause multi-vector MaxSim (vIIs only, r=16) | 0.374 | 0.512 | 0.637 |
| Clause multi-vector MaxSim (vIIs only, r=32) | 0.849 | 0.900 | 0.924 |
| Clause multi-vector MaxSim (vIIs only, r=64) | 0.961 | 0.967 | 0.970 |
| Control: vBox identity check only (clause contains all query content tokens) | 0.997 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox | 0.827 | 0.840 | 0.840 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox | 0.827 | 0.840 | 0.840 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox | 0.828 | 0.840 | 0.840 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) | 0.704 | 0.802 | 0.835 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox | 0.999 | 0.999 | 0.999 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox [GG content channels] | 0.707 | 0.720 | 0.720 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox [GG content channels] | 0.708 | 0.720 | 0.720 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 0.708 | 0.720 | 0.720 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) [GG content channels] | 0.620 | 0.692 | 0.713 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 0.998 | 0.999 | 0.999 |

| Method | stored floats / doc | stored ints / doc | vectors / doc | mult-adds / query | wall s / query |
|---|---|---|---|---|---|
| BM25 (k1=0.9, b=0.4) | 73 | 73 | 0 | 55.8k | 0.0006 |
| Dense single vector (all-MiniLM-L6-v2, d=384) | 384 | 0 | 1 | 19.2M | 0.0007 |
| PhaseIM single vector (D=64 complex = 128 reals) | 128 | 0 | 1 | 6.4M | 0.0004 |
| PhaseIM single vector (D=256 complex = 512 reals) | 512 | 0 | 1 | 25.6M | 0.0010 |
| PhaseIM single vector (D=1024 complex = 2048 reals) | 2048 | 0 | 1 | 102.4M | 0.0023 |
| PhaseIM single vector (D=4096 complex = 8192 reals) | 8192 | 0 | 1 | 409.6M | 0.0081 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=16) | 1871 | 0 | 117 | 3.0G | 0.3265 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=32) | 3741 | 0 | 117 | 6.0G | 0.3490 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=96) | 11224 | 0 | 117 | 18.0G | 0.4511 |
| Clause multi-vector MaxSim (vIIs only, r=16) | 705 | 0 | 44 | 35.2M | 0.1659 |
| Clause multi-vector MaxSim (vIIs only, r=32) | 1410 | 0 | 44 | 70.5M | 0.1344 |
| Clause multi-vector MaxSim (vIIs only, r=64) | 2819 | 0 | 44 | 141.0M | 0.1932 |
| Control: vBox identity check only (clause contains all query content tokens) | 0 | 76 | 0 | 0 | 0.0000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox | 1217 | 76 | 45 | 26.3M | 0.0018 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox | 1922 | 76 | 45 | 27.0M | 0.0018 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox | 3331 | 76 | 45 | 28.4M | 0.0023 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) | 3331 | 0 | 45 | 28.4M | 0.0023 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox | 2819 | 76 | 44 | 141.0M | 0.6917 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox [GG content channels] | 1172 | 76 | 45 | 26.3M | 0.0190 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox [GG content channels] | 1877 | 76 | 45 | 27.0M | 0.0136 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 3286 | 76 | 45 | 28.4M | 0.0057 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) [GG content channels] | 3286 | 0 | 45 | 28.4M | 0.0054 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 2775 | 76 | 44 | 141.0M | 0.2741 |

#### limit-small (46 documents, 1000 queries)

| Method | R@2 | R@10 | R@100 |
|---|---|---|---|
| BM25 (k1=0.9, b=0.4) | 0.992 | 1.000 | 1.000 |
| Dense single vector (all-MiniLM-L6-v2, d=384) | 0.162 | 0.480 | 1.000 |
| PhaseIM single vector (D=64 complex = 128 reals) | 0.390 | 0.771 | 1.000 |
| PhaseIM single vector (D=256 complex = 512 reals) | 0.812 | 0.979 | 1.000 |
| PhaseIM single vector (D=1024 complex = 2048 reals) | 0.983 | 1.000 | 1.000 |
| PhaseIM single vector (D=4096 complex = 8192 reals) | 0.987 | 1.000 | 1.000 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=16) | 0.373 | 0.797 | 1.000 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=32) | 0.633 | 0.937 | 1.000 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=96) | 0.987 | 1.000 | 1.000 |
| Clause multi-vector MaxSim (vIIs only, r=16) | 0.666 | 0.927 | 1.000 |
| Clause multi-vector MaxSim (vIIs only, r=32) | 0.942 | 0.990 | 1.000 |
| Clause multi-vector MaxSim (vIIs only, r=64) | 0.983 | 0.997 | 1.000 |
| Control: vBox identity check only (clause contains all query content tokens) | 0.994 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox | 0.997 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox | 0.998 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox | 0.999 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) | 0.954 | 0.995 | 1.000 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox | 1.000 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox [GG content channels] | 0.997 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox [GG content channels] | 0.998 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 0.999 | 1.000 | 1.000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) [GG content channels] | 0.932 | 0.991 | 1.000 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 1.000 | 1.000 | 1.000 |

| Method | stored floats / doc | stored ints / doc | vectors / doc | mult-adds / query | wall s / query |
|---|---|---|---|---|---|
| BM25 (k1=0.9, b=0.4) | 71 | 71 | 0 | 53 | 0.0001 |
| Dense single vector (all-MiniLM-L6-v2, d=384) | 384 | 0 | 1 | 17.7k | 0.0010 |
| PhaseIM single vector (D=64 complex = 128 reals) | 128 | 0 | 1 | 5.9k | 0.0001 |
| PhaseIM single vector (D=256 complex = 512 reals) | 512 | 0 | 1 | 23.6k | 0.0011 |
| PhaseIM single vector (D=1024 complex = 2048 reals) | 2048 | 0 | 1 | 94.2k | 0.0027 |
| PhaseIM single vector (D=4096 complex = 8192 reals) | 8192 | 0 | 1 | 376.8k | 0.0022 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=16) | 1866 | 0 | 117 | 2.7M | 0.0086 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=32) | 3731 | 0 | 117 | 5.5M | 0.0058 |
| ColBERT MaxSim (answerai-colbert-small-v1, dim=96) | 11194 | 0 | 117 | 16.5M | 0.0068 |
| Clause multi-vector MaxSim (vIIs only, r=16) | 704 | 0 | 44 | 32.4k | 0.0003 |
| Clause multi-vector MaxSim (vIIs only, r=32) | 1408 | 0 | 44 | 64.8k | 0.0001 |
| Clause multi-vector MaxSim (vIIs only, r=64) | 2816 | 0 | 44 | 129.5k | 0.0003 |
| Control: vBox identity check only (clause contains all query content tokens) | 0 | 74 | 0 | 0 | 0.0000 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox | 1216 | 74 | 45 | 55.9k | 0.0009 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox | 1920 | 74 | 45 | 88.3k | 0.0017 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox | 3328 | 74 | 45 | 153.1k | 0.0023 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) | 3328 | 0 | 45 | 153.1k | 0.0015 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox | 2816 | 74 | 44 | 129.5k | 0.0002 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=16 + vBox [GG content channels] | 1171 | 74 | 45 | 55.9k | 0.0066 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=32 + vBox [GG content channels] | 1875 | 74 | 45 | 88.3k | 0.0038 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 3283 | 74 | 45 | 153.1k | 0.0058 |
| DMP-ETM (layer A PhaseIM D=256, k_a=1000) + MW transcoder + vIIs r=64 (no vBox) [GG content channels] | 3283 | 0 | 45 | 153.1k | 0.0172 |
| DMP-ETM (no layer A) + MW transcoder + vIIs r=64 + vBox [GG content channels] | 2772 | 74 | 44 | 129.5k | 0.0101 |


Sanity checks against the paper (Table 4 and Table 5 of arXiv 2508.21038 v2):
* My BM25 on full LIMIT (0.928 / 0.946 / 0.965) is **higher** than the paper's BM25 (85.7 / 90.4 / 93.6). The paper
  evaluates through MTEB; I use my own BM25 with a different tokeniser, no stemming and k1 = 0.9, b = 0.4. The gap is
  unexplained and is an open step (O2).
* Single-vector all-MiniLM-L6-v2 gets R@100 = 0.029 on full LIMIT. That is in the same low range as the paper's
  single-vector models (for example Gemini Embed at 3072 dims: 10.0). MiniLM is not in the paper's tables.
* The paper's multi-vector model (GTE-ModernColBERT: 23.1 / 34.6 / 54.8) is not the one used here
  (answerai-colbert-small-v1, exhaustive MaxSim: 0.750 / 0.901 / 0.950). The two numbers are not comparable without
  running both in MTEB (O2).

## 5. Honest conclusions

1. **The layered ETM as designed does not beat the baselines.** The layer-A door (PhaseIM, 512 reals, k_a = 1000) loses
   about 16% of the relevant documents before the vIIs ever see them. The single-vector bound from the paper bites exactly
   there: PhaseIM alone at 512 reals reaches R@100 = 0.641 and needs about 2,048 reals to saturate (0.940). An ETM whose
   first step is a single vector inherits that bound. No hyperparameter was tuned to rescue it, as the brief requires.
2. **GG content channels, as I read Steven's clarification, make the gated design worse (0.72 vs 0.84 R@100).** The modulus
   abs(sum conj(q) d) is rotation-free, but it also counts imaginary and anti-correlated mass as a match. For a phase code
   whose global phase is fixed by construction, Re<q, d> carries the signal. Without the door, the GG and raw versions are
   equal within 0.001 (R@2 0.998 vs 0.999). My operationalisation may not be what Steven means (see glossary, O3).
3. **The best result is the vBox identity check, and it is lexical.** "One clause of d contains every content token of q" is
   a conjunctive, clause-level exact match. LIMIT is built so that this solves it (each attribute is one clause, and the query
   names it verbatim). The paper's synonym version of LIMIT-small, on which BM25 "drops more than 89%", would very likely break
   it too. That test was not run because the synonym data is not in this repository (O1). This is not evidence about
   DMP; it is evidence about LIMIT.
4. **The finding that is not just lexical: clause granularity beats token granularity at matched budget.** Clause
   multi-vector MaxSim at r = 32 (1,410 floats/doc) gives R@2 = 0.849, while ColBERT-small at 32 dims (3,741 floats/doc)
   gives 0.038. At r = 64 (2,819 floats/doc) it gives 0.961, against ColBERT-small at full 96 dims (11,224 floats/doc) with
   0.750, and it needs about 1/100 of ColBERT's scoring multiply-adds. Caveats: the encoders differ (MiniLM-L6 + PCA
   against a ColBERT checkpoint); the clause splitter matches LIMIT's comma lists exactly, which real text will not; and
   against BM25 the clause layer wins at R@2 (0.961 vs 0.928) but is level at R@100 (0.970 vs 0.965).
5. **What the DMP structure adds is auditability, not recall.** Each query leaves a ledger: factors paid and masses carried
   per step, with message digests. Each part carries a vAPI card with one claim checked on every message and a named open
   slot. The GG gate refuses wrong kinds, expired TTLs, forged payloads and schema drift (`code/tests/test_gg.py`). Each
   result is a vBox that says whether it is closed or which open step it rests on. That is real engineering value, but it
   does not change what can be retrieved. The paper's bound is escaped here only by storing more vectors per document, which
   is the trivial escape the brief warned about. The meaningful comparison is therefore point 4, and there the DMP
   vocabulary plays no causal role.

## 6. Open steps

* **O1** (done 2026-12-10, section 15: the data is public as `orionweller/LIMIT-small-synonyms`) Run the LIMIT-small synonym variant (paper section 5.3). This needs its data, which is not in this repository and
  was not found on the authors' Hugging Face page in a quick search. It is the decisive test for the vBox identity check
  and for the clause layer.
* **O2** Re-run BM25, ColBERT and the clause layer inside MTEB's pinned `w_limit` harness, to explain the BM25 gap and
  compare with GTE-ModernColBERT.
* **O3** Steven's definitions of **vII**, **MW transcoder**, **hyper-layering / GRH transcode** and the **GG channel**
  schema are not in any repository searched. Every implementation of them here is my interpretation and should be checked
  by him.
* **O4** A door that does not use a single vector (for example the identity check or BM25 as layer A, then vIIs) is the
  obvious next design. It was not run here, because adding it after seeing the results would be tuning on the test set.
  It would need a fresh, pre-registered run, ideally on data other than LIMIT.
* **O5** Clause splitting on real text (not comma lists), and a matched-encoder comparison (the same backbone at clause
  and token granularity).
* **O6** A free-embedding-style upper bound for multi-vector budgets (the paper does it for single vectors) was not run.

## 7. Reproduce

```
pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r code/requirements-dmp.txt && pip uninstall -y kernels
python code/tests/test_gg.py
python code/run_dmp_eval.py --dataset limit-small --out results/limit-small.json --threads 4
DMP_ONLY=gg python code/run_dmp_eval.py --dataset limit-small --out results/limit-small-gg.json --threads 1 --skip bm25,dense,colbert,phase,item,idcheck
python code/run_dmp_eval.py --dataset limit --out results/limit-part1-baselines.json --threads 4   # stopped after ColBERT dim 32 (memory); then:
COLBERT_R=0 python code/run_dmp_eval.py --dataset limit --out results/limit-part2-colbert96.json --threads 3 --skip bm25,dense,phase,item,idcheck,dmp
python code/run_dmp_eval.py --dataset limit --out results/limit-part3-dmp.json --threads 3 --skip bm25,dense,colbert,phase
DMP_ONLY=gg python code/run_dmp_eval.py --dataset limit --out results/limit-part4-gg.json --threads 3 --skip bm25,dense,colbert,phase,item,idcheck
python code/make_tables.py results/limit-part*.json results/limit-small*.json
```
Notes on provenance:
* Part 1 ran before the ColBERT search was streamed. The streamed version gave identical LIMIT-small recalls.
* Part 3 ran before the GG/vAPI refactor. The refactored raw path gave identical LIMIT-small recalls for every DMP and
  clause variant; the full-LIMIT raw rows were not re-run after the refactor.
* The control row was added after the first LIMIT-small run and before any full-LIMIT run. The GG variants were added on
  Steven's request after the raw full-LIMIT DMP rows were known. Their design follows his wording, not the results.
* Embedding caches were deleted after the runs to save disk. They are rebuilt on the next run.

## 8. vETM: parallel spokes into a root E0 (Steven's architecture, pre-registered)

Design: `docs/vETM-E0-CLM-design.md`. Pre-registration, committed before any run: `docs/vETM-preregistration.md` (commit `341b9ef`).
Code: `code/dmp_layered/{e0,judge,vetm}.py`, `limit.clm`, `limit-small.registry.json`, `code/run_vetm_eval.py`, tests `code/tests/test_vetm.py`.
Results: `results/vetm-limit.json`, `results/vetm-limit-small.json`, `results/vetm-tables.md`, `results/limit-full.clm`, rejected-unit logs.
Everything about E0, the .CLM format, vII types, the judge and "GG on" for symbolic messages is **my interpretation**; Steven's are the
roles (one root meaning space, hyper-layers attached in parallel through vII-typed vAPIs with the narrow GG channel specs, E0 + .CLM = one vETM,
the label registry, the controlled-English idea, the "many proposers, one judge" model). "CM" = central machine is my reading and unconfirmed.

**Gist.** E0 = a versioned label registry (`LIMIT:DOC:<n>`, `LIMIT:ATTR:<n>`, labels, aliases, statuses, SHA-256) + the controlled-English grammar
`DOC likes ATTR.` / `Who likes ATTR?` + a store of judge-verified claim units. Two proposers (`grammar`, and `vii_proposer` which guesses the nearest
attribute label for each clause) send claim units through a judge adapted from `raredx-check` (PASS / FAIL / OPEN, byte-exact quotes, strict JSON, unknown ID FAIL,
deprecated / ambiguous / merged ID or ambiguous alias OPEN). Only PASS units enter E0.claims. Queries are compiled into registry IDs. Spokes (`phase`,
`vii_scorer`, `identity`, `claims`) all score every document or return a set, in parallel, and the hub adds the scores. No spoke gates another.
Messages carry registry numbers, integers and a quote hash, never text (new GG kinds `query_ids`, `claim_units`, `spoke_scores`; `GG_VERSION` is now 3, fields of the old kinds unchanged).

**Results** (full table with both GG modes in `results/vetm-tables.md`; R@2 / R@10 / R@100):

| Arm | full LIMIT, GG off | full LIMIT, GG on | LIMIT-small, GG off |
|---|---|---|---|
| BM25 (first report) | 0.928 / 0.946 / 0.965 | | 0.992 / 1.000 / 1.000 |
| Clause vectors r=64 (first report) | 0.961 / 0.967 / 0.970 | | 0.983 / 0.997 / 1.000 |
| ColBERT-96 (first report) | 0.750 / 0.901 / 0.950 | | 0.987 / 1.000 / 1.000 |
| Chained DMP-ETM (first report) | 0.828 / 0.840 / 0.840 | 0.708 / 0.720 / 0.720 | |
| **A1 E0-constructive** | **1.000 / 1.000 / 1.000** | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A1 drop `grammar` | 0.954 / 0.954 / 0.954 | 0.954 / 0.954 / 0.954 | 0.955 / 0.955 / 0.955 |
| A1 drop `vii_proposer` | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| **A2 numeric hub** (phase + vii_scorer + identity) | **0.996 / 0.998 / 0.998** | 0.996 / 0.998 / 0.998 | 1.000 / 1.000 / 1.000 |
| A2 drop phase | 0.999 / 0.999 / 0.999 | 0.998 / 0.999 / 0.999 | 1.000 / 1.000 / 1.000 |
| A2 drop vii_scorer | 0.971 / 0.991 / 0.992 | 0.971 / 0.991 / 0.992 | 0.996 / 1.000 / 1.000 |
| A2 drop identity | 0.958 / 0.967 / 0.972 | 0.956 / 0.964 / 0.967 | 0.985 / 0.999 / 1.000 |
| **A3 full vETM** (phase + vii_scorer + claims) | **1.000 / 1.000 / 1.000** | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop phase / drop vii_scorer | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop claims | 0.958 / 0.967 / 0.972 | 0.956 / 0.964 / 0.967 | 0.985 / 0.999 / 1.000 |
| Re-run of the clause-vector baseline | 0.961 / 0.967 / 0.970 | 0.959 / 0.965 / 0.967 | 0.983 / 0.997 / 1.000 |

The re-run baselines agree with the first report within 0.001 (BM25 re-run 0.9285 / 0.9455 / 0.9645; the first report prints 0.928 / 0.946 / 0.965 at three decimals).

**Against the pre-registered criteria**

| Criterion | Outcome |
|---|---|
| A1 primary, (a) recall at every k >= the larger of BM25 and clause vectors, full LIMIT and LIMIT-small, GG off and on | met (1.000 against 0.961 / 0.967 / 0.970 at best; LIMIT-small 1.000 against 0.992 / 1.000 / 1.000) |
| A1, (b) integrity checks 1 to 6 | all hold (next table) |
| A1, (c) storage within 3,331 numbers per document | met: 69.4 numbers per document with attribute IDs only, 159.4 with byte spans, registry share (24.4) included; LIMIT-small 709.6 / 799.6 (the registry of 1,067 attributes is shared by only 46 documents) |
| **A1 verdict** | **SUCCESS** on the criteria as written |
| A2 >= BM25 at every k, full LIMIT | met (0.996 / 0.998 / 0.998 against 0.928 / 0.946 / 0.965): the parallel hub removes the failure of the chained design |
| A3 >= max(A1, A2) - 0.005 | met (1.000) |
| GG parity of numeric spokes within 0.01 | met: largest difference 0.005 (A2 drop identity, R@100, full LIMIT); A1 and its E0 are identical with GG on and off |
| Storage ceiling of 3,331 numbers per document for **A2 and A3** | **not met on a strict count of every number**: A2 3,431.9 (3,386.9 with GG), A3 3,490.9 (3,445.9). The pre-registration says "floats only" and also "registry share included"; read strictly, A2 and A3 are over by about 100 to 160, because of the 76 identity integers and the registry share. Read as floats only, the vectors alone are 3,331 (the first report's number) and meet it. I report it as a miss under the strict reading. |

**Integrity** (full LIMIT unless noted; the LIMIT-small values are in the JSON)

| Check | Result |
|---|---|
| Registry | 51,848 entries (50,000 doc, 1,848 attr), 2,920 alias strings, 1 alias string maps to two IDs, 4,888,492 bytes, SHA-256 `02f21e6cd19b829ade64365a4a48b7f9332fdccb46317180eab2b77ade5f9a5a`, same hash on rebuild; no entry is deprecated, merged or ambiguous (LIMIT-small: 1,113 entries, `ecd4f7fe...`) |
| Conservation (proposed = PASS-new + PASS-dup + FAIL + OPEN), asserted in the run | `grammar` 2,250,000 proposed = 2,250,000 PASS-new, 0 FAIL, 0 OPEN. `vii_proposer` 2,202,715 proposed = 0 PASS-new + 2,146,074 PASS-duplicate + 56,641 FAIL + 0 OPEN. |
| Why the `vii_proposer` units fail | 50,000 are each document's last clause ("Lotteries and Levels": two items in one clause, so the span is not an item); 5,430 are the two fragments ("the St" and "Louis Cardinals", 2,715 each) of the item "the St. Louis Cardinals", which the generic clause splitter cuts at the full stop; 1,211 are first clauses whose nearest label is wrong (support FAIL). The grammar reads "St. Louis" correctly. |
| Grammar OPEN regions (tails the grammar cannot split) | **0** documents out of 50,000. Every document has exactly 45 items. My prediction that OPEN tails would cost recall was wrong for this corpus. |
| Independent re-check of every E0 unit (separate str-based reading) | 0 violations in all three E0 variants. Caveat: it implements the same grammar again, so it is a check on the code path, not an independent definition. |
| Judge attack (10,000 mutations, seed 0, plus 900 through the strict JSON path) | 0 PASS. Shifted span 2,000 FAIL; other attr 2,000 FAIL; unknown ID 2,000 FAIL; extended span 2,000 FAIL; attr deprecated in a registry copy 2,000 OPEN; JSON duplicate key, extra free-text field and non-UTF-8 byte 300 FAIL each; 300 of 300 unmutated JSON units PASS. |
| GG parity of E0 | the E0 built with GG on has the same SHA-256 as with GG off in all three variants; recalls equal |
| Query compile | 1,000 of 1,000 queries resolved by exact label, 0 OPEN, 0 round-trip violations. The grammar tests (`test_vetm.py`, 9 tests, with `test_gg.py`) cover the round trip, OPEN and FAIL paths, the .CLM loader (each broken .CLM is refused) and every declared vAPI message against its GG spec. |
| Effect of OPEN on recall | none in the main run: all 2,000 (query, relevant document) pairs are matched by A1. |

**Stress S1** (full LIMIT, A1 against BM25 and clause vectors on the same perturbed text; a diagnostic, not a pass or fail):

| Perturbation | A1 R@2 / R@10 / R@100 | BM25 | Clause vectors r=64 | A1 OPEN queries |
|---|---|---|---|---|
| S1a lower-case, hyphen as space | 0.999 / 0.999 / 0.999 | 0.929 / 0.946 / 0.965 | 0.961 / 0.967 / 0.969 | 1 (alias maps to two IDs) |
| S1b S1a and drop a trailing `s` | 0.995 / 0.995 / 0.995 | 0.549 / 0.595 / 0.615 | 0.882 / 0.914 / 0.934 | 5 (4 unresolved, 1 ambiguous) |

The aliases are made by the same rules as the perturbations, so this tests the alias mechanism and nothing semantic. A true paraphrase test was not run (the paper's synonym set is not in this repository); A1 would score about 0 on it by construction.

**Ablation reading** (full LIMIT, R@2 drop of more than 0.002 = contributes): `grammar` contributes (-0.046), `vii_proposer` is redundant (0.000); `vii_scorer` contributes to A2 (-0.025), `identity` contributes most (-0.038), `phase` is redundant and slightly harmful in A2 (+0.003 when dropped); in A3 `claims` contributes (-0.042), and `phase` and `vii_scorer` are redundant.

**Predictions checked.** Right: A1 about 0.99 or higher; `vii_proposer` redundant and visibly failing; dropping `grammar` lowers A1; A2 about 0.99 or higher with `identity` the strongest spoke and `phase` redundant; GG parity; S1a close to unperturbed, S1b a small loss. Wrong: that recall losses would come from OPEN tails (there are none).

**What this does and does not show.**
* The sign-rank bound does not apply to E0.claims (a set of IDs per document, dimension equal to the vocabulary) or to the clause-point sets (max-sim, not one dot product). It does apply to the `phase` spoke (one point per document), which is why that spoke may only add a score and never gates. The failure of the chained design came from the door; making the layers parallel removes it, as A2 shows (0.996 against 0.828).
* **A1's 1.000 is exact structure, not meaning.** LIMIT's documents are one rigid sentence form with 45 items each, and the queries are exact attribute strings. A1 is an inverted index over registry IDs plus a judge. It matches the first report's finding that the lexical identity check alone reaches 0.997. It would give about 0 on paraphrases and new words (OPEN by design), and it costs a registry (4.9 MB here, 24.4 numbers per document), a judge pass over 4.4 million proposed units (about 36 s without GG and 50 s with GG on this box, indicative), and a grammar that must be written for each corpus. What it buys is that every unit in E0 has a byte-exact source, and everything else is logged as FAIL or OPEN.
* The numeric hub A2 needs no registry-checked units and reaches 0.996 without the E0.claims store. Its identity spoke is lexical.
* No Lean, no Arsenal, no CMOS or CM run, no Wikidata arm (needs live lookups; the main run is offline by design), no paraphrase data.

**Deviations from the pre-registration.**
1. Two of my own bugs were found on the first LIMIT-small runs and fixed before any recall was printed: the judge continued after an unknown attribute ID (crash), and the re-check did not accept the first item with its frame. The runner also had a BM25 conversion bug (crash). No arm configuration changed.
2. After the first full run began I added one rule to the judge: an alias match is OPEN when the quoted item is the exact label of another attribute. The final code was run again on both datasets; all recalls and E0 hashes are identical to the first full run.
3. The pre-registered rejected-unit log (56,641 lines, 13.5 MB, under the 50 MB cap) is committed gzipped (`results/vetm-rejected-limit.jsonl.gz`).
4. The spoke query codes are computed per registry attribute from the rendered sentence "Who likes <label>?" instead of per query text. They are identical for the 1,000 resolved queries.

**Open steps for this section.** (V1) Steven to check my readings: vII as a type, the frames, CM, the grammar. (V2) A paraphrase / synonym set, to see what OPEN costs when meaning matters; a fallback from OPEN queries to the numeric spokes would then be a design to pre-register. (V3) A second corpus whose sentences are not rigid, to test the grammar and judge outside LIMIT. (V4) The Wikidata cross-check arm. (V5) The MTEB cross-check (O1) is still open. (V6) A re-check that does not share the grammar's definition of an item.

Reproduce: `python code/tests/test_vetm.py && python code/tests/test_gg.py`; `python code/run_vetm_eval.py --dataset limit-small --out results/vetm-limit-small.json`; the same with `--dataset limit --out results/vetm-limit.json` (needs the CPU environment of section 7 plus `pyyaml`); `python code/make_vetm_tables.py results/vetm-limit.json results/vetm-limit-small.json`.

## 9. Run 3: explicit vII codecs, one door per layer, and a test on reworded questions (Quora)

### Plain-English summary
1. Each layer now has its own clear way of packing and unpacking its facts, and unpacking always gives back exactly the original.
2. This packing uses an XOR with the previous fact and then drops the zeros at the front; it shrinks each fact from 40 bytes to about 15.
3. It is not fast: packing and unpacking together are about 100 times slower than simply writing the plain numbers.
4. Each layer now talks to the central store through exactly one checked door, and the older LIMIT results did not change.
5. On real questions worded differently (Quora), the full setup scores 0.838 against 0.728 for the keyword baseline and 0.875 for a plain text-meaning model.
6. So it beats keywords but loses to the text-meaning model; the pre-registered pass/fail test is not passed.
7. The central store only "knew" the answer for 16.75% of questions, and on those it actually made results worse.
8. My honest answer: the design works as plumbing, but it has not yet shown an advantage on natural, reworded text.

### 9.1 What was done, and whose idea it is
* Pre-registration: `docs/run3-preregistration.md` (commit `8f25463`), with amendment 1 written after only the limit-small check had run.
* [S] Steven (pt1211u): "vIIs are the defined encoding/decoding pattern for each hyper layer"; XOR and dropping the leading 0; "The GG-Channel is the one door per layer to the root E0 ETM".
* The toy: `StevenHrovat/im` @ `6b37eb2`, `arsenal/core/ArsenalCore/Toy.lean` (rotl / rotr, `rotl_eq_double_iff`, `moin_byte`, `rotl_never_smelly`, `vx_rotl`) and `arsenal/Arsenal/Decode.lean` (`Smelly`). **There is no XOR in the toy**; the XOR step is from Steven's sentence.
* [I] Ours: the concrete codec (XOR with the previous value in the column, 7-bit length per word, the kept bits), the numeric "nearest code" decoder, the door code, the E0 grammar for natural text (E0-TEXT-1) and the fallback rule.

### 9.2 Codec and doors (full LIMIT grammar units, 2,250,000; `results/run3-codec-bench.json`)
| Codec | Bytes per unit | Round trip, units/s, per message | Round trip, units/s, bulk | Wrong round trips |
|---|---|---|---|---|
| XOR + leading zero (prev, main) | 14.89 | 91,319 | 115,944 | 0 |
| XOR + leading zero (key) | 43.97 | 75,697 | 104,363 | 0 |
| Plain int64 | 40.00 | 10,481,847 | 100,802,734 | 0 |
| JSON | 85.88 | 538,023 | 561,529 | 0 |

* Size: the main codec uses 0.37x the bytes of plain int64 and 0.17x of JSON. Every kept word starts with a 1 (checked), i.e. nothing more to drop.
* **Speed: the pre-registered criterion (faster than plain) fails.** Round trip, the codec is about 115x slower than plain per message and about 870x slower in bulk; it is also slower than JSON (5.9x per message). Timings are wall-clock medians of 5 on a shared box; even allowing for noise, no reading makes the codec faster.
* The toy's facts are re-checked in Python over all 256 bytes and every word of 1..16 bits (`code/tests/test_vii.py`, all pass).
* Refactor check (`results/run3-limit-compare.json`): full LIMIT and limit-small with codecs and one door per layer: all 24 recall rows, the E0 hashes, the stress block and the registry hash equal run 2; judge attack 0 PASS.
* Numeric "nearest code" vII: LIMIT attributes 0 of 1,067 wrong; Quora query entries 1 of 10,000 wrong (both numeric spokes).

### 9.3 Paraphrase test: BEIR Quora test split (522,931 documents, 10,000 queries; `results/run3-quora.json`)
Evaluation as BEIR (query-id equal to a corpus id is removed; here no query id is a corpus id). nDCG@10 unless noted.

| Arm | nDCG@10 | Recall@2 | Recall@10 | Recall@100 |
|---|---|---|---|---|
| BM25 (ours) | 0.728 | 0.667 | 0.831 | 0.942 |
| Dense (MiniLM, one vector) | **0.875** | 0.814 | 0.950 | 0.994 |
| Q1 E0 alone | 0.095 | 0.091 | 0.098 | 0.100 |
| **Q2 vETM (E0 + fallback)** | **0.838** | 0.773 | 0.937 | 0.994 |
| Q3 numeric hub (no E0) | 0.851 | 0.787 | 0.940 | 0.994 |
| Q2 drop phase | 0.849 | 0.785 | 0.937 | 0.992 |
| Q2 drop vii_scorer | 0.707 | 0.641 | 0.818 | 0.941 |

Split by what E0 did (nDCG@10):

| Arm | Resolved (1,675 queries) | Fallback (8,325 queries) |
|---|---|---|
| BM25 (ours) | 0.734 | 0.726 |
| Dense | 0.883 | 0.874 |
| Q1 E0 alone | 0.567 | 0.000 |
| Q2 vETM | **0.778** | 0.850 |
| Q3 numeric hub | 0.852 | 0.850 |

* **Resolved versus fallback:** E0 resolved 1,675 of 10,000 queries (16.75%) and 8,325 fell back. Reasons for OPEN: empty match set 8,199 (no document mentions every content term), unresolved term 126.
* GG on versus off: the largest metric difference is 0.0007 (the parity criterion, within 0.005, holds). 0% of the Q2 rankings are identical with GG on, so GG slightly reorders ties or near-ties without changing scores much (interpretation).
* Integrity: 5,745,575 units proposed and all PASS; E0 identical with GG on and off; independent re-check 0 violations; judge attack 0 PASS (deprecated terms give OPEN).
* Storage (numbers per document): E0 units x3 = 33.0; door code 15.77 bytes per unit; phase 512; vii_scorer 478.0; Dense 384.

### 9.4 Pre-registered verdict
* **P1 (Q2 >= both BM25 and Dense on nDCG@10 and Recall@100): FAILS.** Q2 beats BM25 (0.838 vs 0.728) but is below Dense (0.875). Recall@100: Q2 0.9943, BM25 0.9417, Dense 0.9944. At most "partial" by the pre-registered wording only if it beat one baseline on both metrics; it does (BM25), so **partial**.
* **P2 (does E0 help on paraphrases): hurts.** Q2 minus Q3 = 0.838 - 0.851 = -0.012, below -0.005. On the resolved subset Q2 is 0.778 and Q3 is 0.852.
* **Is the DMP-native approach viable?** As plumbing, yes: one codec per layer, one door per layer, lossless packing, the judge stays sound, and the LIMIT results are unchanged. As a way to beat strong text-meaning retrieval on natural, reworded text, **not on this evidence**: the symbolic core helps little because exact word matches rarely capture rewording, and where it does fire it pushes the ranking down. The useful part of the hub here is the clause-vector spoke (dropping it costs 0.131 nDCG@10). This is an interpretation from one dataset and one pre-registered test.

### 9.5 Caveats and flags
* **Our BM25 is 0.728, the BEIR paper reports 0.789** (arXiv 2104.08663 v4, Table 2). The gap is open. Our tokeniser (`[a-z0-9]+`, no stemming or stopword list) and parameters (k1 0.9, b 0.4) likely differ from BEIR's; this is a guess, not checked.
* **300 round-trip violations in the query compile check.** In all 300 the term list contains the token "and". The question grammar uses " and " as its list separator, so a sentence such as "... hardware, and and networking?" cannot be read back (the parser returns None). The terms used for retrieval are unaffected by this check, but the grammar is not fit for natural text with the word "and" as content; this is a real flaw to fix (e.g. quote term labels). Of the 300, 64 are resolved queries and 236 are OPEN.
* **Predictions versus outcome (pre-registration section 3.4):** "under 30% resolved" held (16.75%); "Q2 close to Q3, possibly slightly worse" held (slightly worse); "Dense beats BM25" held; "codec smaller and slower than fixed-width int64" held.
* Other: Quora's licence is "subject to Quora's Terms of Service, allowing for non-commercial use"; the data are not in the repository. The match set M of resolved queries has a median size of 1. No second proposer for Quora was built.

### 9.6 Open steps
Fix the "and" grammar flaw; find the BM25 gap; Wikidata arm; CMOS/CM; an independent re-check of these runs.

### 9.7 Reproduce
```
python code/tests/test_vii.py; python code/tests/test_e0_text.py
python code/compare_runs.py results/vetm-limit.json results/run3-limit.json
python code/bench_vii.py --out results/run3-codec-bench.json
python code/prep_quora_embeddings.py 4
python code/run_quora_eval.py --out results/run3-quora.json
python code/probe_quora_roundtrip.py
```

## 10. Run 4: a Rust codec, the grammar fix, and an encoder at the GG door

### Plain summary
1. The packing code now runs in Rust and gives exactly the same bytes as the Python version, with no errors.
2. It is still about 3 times slower than writing plain numbers, but its smaller size wins once the data has to travel over a normal network link.
3. A new "door" step now matches a reworded question to known questions; it can answer for about three in four questions, up from one in six.
4. That lifts the score from 0.851 to 0.863, but a plain text-meaning model still scores higher (0.875), so the real win bar is missed.
5. The "chain" code that shortens itself keeps reworded pairs together often, but used for search it made results worse (0.698).

### 10.1 Setup
Pre-registration `docs/run4-preregistration.md` (commit `9b11260`), amendment 1 for the chain arm (commit `e05c92e`), both before any run 4
measurement. Steer: Steven, pt1214u ("a custom, highly performant, language to embedding encoder ... custom c/rust tooling"). Everything concrete is my interpretation [I].
Code: `rust/vii` (codec, plain-32/64 baselines, E0-TEXT-2 grammar; no external crates), `code/export_units_run4.py`, `code/run4_codec_bars.py`,
`code/run4_quora.py` (resumable, cache in `cache/run4/`). Results: `results/run4-rust-codec*.json`, `results/run4-codec-bars.json`,
`results/run4-quora.json`; logs in `logs/`.

### 10.2 Part A: Rust codec (full LIMIT grammar units, 2,250,000 in 50,000 messages; release build, median of 7; shared 8-core box)
| Version | Packed round trip, units/s | Plain-32 units/s | Ratio | Break-even link speed |
|---|---|---|---|---|
| v1 (first port) | 5.41 M | 42.5 M | 0.127 | 56 MB/s |
| v2 (one-load bit reader) | 11.26 M | 50.4 M | 0.223 | 132 MB/s |
| v3 (8-byte writer flush) | 14.45 M | 46.5 M | 0.311 | 191 MB/s |
v2 and v3 were made **after seeing v1**; the bars below use v3, the v1 figures are reported here.
Bytes per unit: packed 14.889, plain-32 24.0 (u32 x 4 + u64 qhash), plain-64 40.0. Python run 3 for reference: 0.091 M units/s (v3 is about 158x that).

| Bar | Result |
|---|---|
| A1 zero round-trip violations; Rust bytes = Python bytes | **PASS** (0 violations; 50,000 of 50,000 messages byte-identical; every kept word starts with a 1) |
| A2 bytes per unit 14.89 +- 0.01 | **PASS** (14.889) |
| A3 within 2x of plain-32 | **FAIL** (0.311x; v1 0.127x) |
| A4 packed beats plain-32 end to end at 1 Gbit/s | **PASS for v2 and v3** (v3: 0.424 s vs 0.480 s; break-even 191 MB/s); FAIL for v1 |
| A5 measured file write + fsync + read + decode | **FAIL** (0.268 s vs 0.183 s; page cache, local disk) |

### 10.3 Grammar fix E0-TEXT-2
Question form is now a comma list only ("Which documents mention what, and, networking?"). **G1 PASS:** 15,000 term lists (test + dev),
1,634 of them contain the token "and"; Python 0 violations, Rust 0 violations, Rust sentences equal to Python's in 15,000 of 15,000.

### 10.4 Part B: the door encoder on Quora (test split, 10,000 queries; tau chosen on dev = 0.88)
The door: MiniLM vector of the query; the nearest E0 documents (cosine >= tau, at most 10) that also hold a verified unit for one of the
query's content terms; resolved -> these first (ordered by the numeric spokes), then Q3; otherwise OPEN -> Q3. The door never reads qrels;
tau was the best of 20 values on the 5,000 dev queries (dev nDCG@10 0.864 vs dev Q3 0.851). Dev and test share no query.

| Arm (nDCG@10) | All | Resolved (74.59 %) | Fallback (25.41 %) |
|---|---|---|---|
| Dense MiniLM (run 3 baseline) | **0.875** | 0.899 | 0.806 |
| Q3 numeric hub | 0.851 | 0.874 | 0.781 |
| **Q4 door encoder (primary)** | **0.863** | **0.891** | 0.781 |
| Q4c door, cosine order (variant) | 0.866 | 0.895 | 0.781 |
| Q5 residual chain (amendment 1) | 0.698 | 0.643 (its own 74.2 % resolved) | - |
Q3 reproduces run 3 exactly (0.8506). Recall@100: Q4 0.9945, Q3 0.9945, Dense 0.9944 (run 3).

| Bar | Result |
|---|---|
| B1 resolved share > 16.75 % | **PASS** (74.59 %) |
| B2 resolved Q4 >= 0.852 | **PASS** (0.891; Q3 on the same queries 0.874) |
| B3 overall Q4 >= Q3 0.851 | **PASS** (0.863) |
| B4 overall Q4 > Dense 0.875 (the real win) | **FAIL** (0.863, -0.012) |

* Where the gap to Dense comes from (interpretation): on fallback queries Q4 is Q3 (0.781) and Dense is 0.806; on resolved queries Q4 is
  0.891 and Dense 0.899. The door helps the hub, but the hub's own numeric spokes stay below a single MiniLM vector.
* Latency per query (1,000 test queries, 4 threads): MiniLM encode median 5.0 ms (p95 6.6); door search float32 17.0 ms (p95 29.6);
  int8 index (numpy, converted in chunks) 141 ms (p95 223): 4x smaller (203 MB vs 803 MB) but **slower** in numpy; same resolved set as
  float32 for 96.5 % of queries. A real int8 kernel (Rust / ONNX) was not built.
* Leakage guard: tau from dev only, test run once; MiniLM's public training mix includes Quora duplicate data, which affects Dense and the door alike.

### 10.5 Q5, the chain-like code (amendment 1; unsupervised, not contrastive)
Six residual stages of 256 centroids fitted on 100,000 corpus vectors; a query's chain stops at the first length where one more stage no
longer changes its nearest E0 document. Mean chain length 2.88 stages (counts 1: 906, 2: 3,590, 3: 2,745, 4: 1,657, 5: 744, 6: 358).
Held-out pairs (the 15,675 test qrels pairs): the query and its duplicate share the first 1 / 2 / 3 stages in 78.8 % / 50.2 % / 29.6 %, against
0.42 % / 0.006 % / 0 % for random pairs. As a door, Q5 nDCG@10 is 0.698 (Q3 on its resolved queries 0.849): sharing a prefix is too coarse
to rank by. The contrastive version on a leak-free train set is pre-registered as run 5 (BEIR Quora has no train split).

### 10.6 Is it viable?
The DMP pieces work as engineering: exact codec, fixed grammar, a door that resolves three quarters of reworded questions and improves the
hub. They do not yet beat a plain sentence-embedding model on paraphrase retrieval; the remaining gap sits in the numeric hub, not in E0.
Next steps: a numeric spoke at least as strong as Dense (or Dense itself as a spoke), a contrastive chain (run 5), a real int8 kernel, the BM25 gap from run 3.

## 11. Run 5: the contrastive chain and the fallback fix

### Plain summary
1. We trained the encoder on about 107,000 pairs of same-meaning Quora questions, after removing every question that appears in the test or tuning sets.
2. The training made the encoder slightly worse here (0.871 against 0.875), and its chains were less, not more, shared between same-meaning questions.
3. The trained chain did search a little better than last time (0.719, up from 0.698), but it is still far below the plain model.
4. Replacing the weak fallback with the plain model simply copies the plain model on those questions, and the result (0.873) is still a hair below it.
5. So far nothing in the layered design beats a plain off-the-shelf sentence model on this test.

### 11.1 Setup
Pre-registration `docs/run5-preregistration.md` (commit `e0627e5`), before any run 5 measurement. Code `code/run5_quora.py` (resumable;
reuses run 4's E0, Q3 lists and dev embeddings). Results `results/run5-quora.json`, log `logs/run5-quora.log`. Steer: Steven pt1215u / pt1216u.
Design [I]: a linear contrastive adapter on frozen MiniLM vectors (InfoNCE, temperature 0.05, batch 512, 3 epochs, in-batch and non-duplicate
hard negatives); the chain is run 4's residual quantiser (6 x 256, k-means) fitted on the trained vectors, with the same adaptive stop rule.

### 11.2 Leak filter (original Quora pairs, 404,290; BEIR IDs are the release's qids)
Forbidden: 38,301 IDs (all test and dev queries and all their relevant documents) and 38,255 normalised texts. Dropped 52,445 pairs by ID and
164 more by text only; kept 351,681 pairs (107,223 duplicates, 244,458 non-duplicates; 493,388 questions). After filtering, 0 training
questions match a forbidden ID or text. Training loss 0.598 (first step) -> 0.497 (last epoch mean). tau for the trained door chosen on dev: 0.84.

### 11.3 Results (BEIR Quora test, 10,000 queries, run once; nDCG@10)
| Arm | All | vs Dense 0.875 | Resolved share | Resolved (Dense on same) | Fallback (Dense on same) |
|---|---|---|---|---|---|
| Dense (MiniLM) | 0.875 | - | - | - | - |
| Dense-T (trained vector) | 0.871 | -0.004 | - | - | - |
| Q5T trained chain | 0.719 | -0.156 | 58.6 % | 0.626 (0.875) | 0.851 (0.877) |
| Q4T trained door, fallback Q3 | 0.865 | -0.010 | 87.0 % | 0.879 (0.888) | 0.772 (0.789) |
| Q6 door (run 4), fallback Dense | 0.873 | -0.003 | 74.6 % | 0.895 (0.899) | 0.806 (0.806) |
| **Q6T trained door, fallback Dense-T (primary)** | **0.864** | -0.012 | 87.0 % | 0.880 (0.888) | 0.755 (0.789) |
On dev, Dense-T is also below Dense (0.868 vs 0.876), so the drop is not a test-only accident.

Chain (trained): mean length 3.16 stages over the test queries (1: 691, 2: 2,924, 3: 2,824, 4: 1,912, 5: 994, 6: 655); run 4: 2.88.

Prefix sharing on the 15,675 held-out test pairs (query and its duplicate share the first k stages):
| | 1 stage | 2 stages | 3 stages |
|---|---|---|---|
| Before (run 4, untrained) | 0.788 | 0.502 | 0.296 |
| After (trained) | 0.757 | 0.419 | 0.213 |
| Random pairs (after) | 0.004 | 0.0001 | 0.0001 |

### 11.4 Bars
| Bar | Result |
|---|---|
| C1 leak filter clean | **PASS** (0 ID and 0 text overlaps) |
| C2 prefix sharing at 2 stages >= 0.502 + 0.05 | **FAIL** (0.419; training lowered it) |
| C3 Q5T > 0.698 | **PASS** (0.719) |
| C4 Q6 >= Dense 0.875 | **FAIL** (0.873) |
| C5 Q6T > Dense 0.875 (the real win) | **FAIL** (0.864) |

### 11.5 What this means (interpretation)
* The fallback fix collapses into Dense, as pre-registered: on the fallback quarter Q6 **is** Dense (0.806 = 0.806). The small remaining loss
  comes from the resolved queries, where putting the verified matches first and ordering them by the numeric spokes is slightly worse than
  Dense's own order (0.895 vs 0.899).
* The adapter did not help: all-MiniLM-L6-v2 was already trained on Quora duplicate data (its public training mix lists it), so a linear
  adapter on top has little to add and here lost a little. This is a likely explanation, not a tested one.
* Prediction misses: I predicted C2 would pass and that training would help Dense-T; both were wrong.
* Not done: a chain trained end to end (stages with a contrastive loss), and a stronger trained encoder (fine-tuning MiniLM itself).
  Both are larger than this run.

## 12. Run 6: the asking mechanism in D6 operators

### 12.1 Plain summary
The asking mechanism works as a language: every question of the three benchmarks was rewritten into a D6-style sentence and read back
without a single error (0 violations), and on LIMIT it gives the exact answer (Recall 1.000, like run 2). On Quora it scores 0.869,
below the run-4 door (0.863 is the bar; it passes that one) and below plain Dense (0.875). On NFCorpus it scores 0.316, above our BM25
(0.305) but not above Dense (0.317). After the test run I tried switching off the "posed" (soft) words that re-sort the exact matches:
that raises Quora to 0.874 and NFCorpus to 0.320 (above Dense). This is a post-hoc check, not a pre-registered result.

### 12.2 Operators (Step 1, docs/asking-operators.md, commit b9e43df)
Source: gravity @ d0593d0, docs/paper/D6/draft/.

| Op | D6 (quoted) | Source | Run-6 use [I] |
|---|---|---|---|
| `.` | "contains" / "(included)" / "IM's operator of inclusion (R.10a)" | 00-abstract-introduction.md:199, :126, :209; 15-appendix-e-explanation.md:53 | `."label"`: answer included in the E0 docs for that label |
| `!` | "states" / "settled by a certificate anyone can check" | 00:199, :126-127, :373 | `."label"!` = hard: filters by verified E0 units only |
| `?` | "asks" / "does it exist" / "posed, never assumed" | 00:199, :126, :372, :115 | ends the sentence; no `!` = posed, ranks only |
| `;` | "a decidability edge" | 00:199-200, :363 | exact part left; unnamed residue right (fuzzy only) |
| `:` | "a commutative property" | 00:200, :364 | joins constraints: hard ones intersected, soft ones counted |
| `,` | **[undefined]** | only inside the literal `"{inf,2,3}!"?"R136a1"`, 00:196; :386 is about status marks | outside the grammar (OPEN) |
| `()` | **[undefined]** | "SO()" once, d6full 13-appendix-r-readings.md:658 | grouping only |
| `""` | "the empty set" | 00:200 | quotes labels; `""` alone rejected |

Alternatives (OR) are not defined in D6, so they are not supported.

### 12.3 Build (Step 2)
* Parser and renderer for E0-ASK-1: `code/dmp_layered/ask.py`; unit tests `code/tests/test_ask.py` (3 ok: `,` -> OPEN, `""` rejected,
  unknown label -> OPEN, no `?` -> OPEN, `()` changes nothing).
* Rewriter: question words that are exact E0 TERM labels with df <= 0.5 N are named; the run-4 door's nearest document (cosine >= tau, chosen on
  dev) makes its verified named words hard `."w"!`; other named words are posed; unnamed words go after `;`. LIMIT uses the run-2 exact
  attribute lookup. Example: `."heme"! : ."iron"!?`
* Execution: exact set H = intersection of the hard labels' E0 document sets; H first, ordered by posed count then MiniLM cosine of the
  whole question; the rest from Dense. No hard label or empty H -> Dense.
* Tie-break and a separately labelled gold ORACLE arm (below).

### 12.4 Pre-registered results (docs/run6-preregistration.md, commit d6a3dd6; results commit 02672f9)
| Bar | Result | Numbers |
|---|---|---|
| P1 parser round trip | **PASS** | 0 violations: LIMIT 1,000, Quora 45,000, NFCorpus 1,791 sentences; unit tests ok |
| L1 LIMIT = A1 1.000 and > BM25 | **PASS** | Recall@2/10/100 1.000/1.000/1.000 = A1; BM25 0.9285/0.9455/0.9645 |
| K1 Quora >= run-4 door 0.863 | **PASS** | asking 0.8686 |
| K2 (win) Quora > Dense 0.875 | **FAIL** | 0.8686 vs 0.8755 |
| N1 NFCorpus >= our BM25 | **PASS** | 0.3164 vs 0.3054 |
| N2 (win) NFCorpus > our Dense | **FAIL** | 0.3164 vs 0.3167 |

Details (test splits, run once):
* **Quora** (tau 0.98 from dev): exact set for 16.83 % of queries (1,683). On those: asking 0.9044, Dense 0.9452. Fallback part
  (8,317): 0.8614 = Dense. Residue-only fuzzy ablation: 0.8650.
* **NFCorpus** (tau 0.80 from dev): exact set for 4 of 323 queries (1.24 %). On those 4: asking 0.5851, Dense 0.6045. 25 queries had
  no named word. Pre-registered prediction "hard intersection often empty" held.
* **LIMIT**: every query has an exact set of 2 documents (mean, max, min 2.0); E0 units 2,250,000, SHA-256 equal to run 2's.

Ties (top group with equal posed count, more than one document):

| | queries with exact set | ties | tie rate | one extra attribute resolves the tie | ORACLE (gold answer) |
|---|---|---|---|---|---|
| LIMIT | 1,000 | 1,000 | 100 % | 1,000 (100 %) | Recall@2 1.000; 1,000 asked, 1,000 kept sides single |
| Quora | 1,683 | 349 | 20.7 % | 149 (42.7 %) | nDCG@10 0.8687 (main 0.8686); 235 asked, 127 kept sides single |
| NFCorpus | 4 | 2 | 50 % | 0 | 0.3164 (unchanged); 1 asked |

Latency per query (rewrite + parse + execute + door search; MiniLM encoding of the question excluded; median / p95):
LIMIT 0.021 / 0.031 ms; Quora 14.6 / 25.1 ms; NFCorpus 8.0 / 8.2 ms (the NFCorpus number differs from Quora mainly by corpus size).

### 12.5 POST-HOC diagnostic (not pre-registered; after seeing the test results; commit 653836a)
Posed (soft) labels no longer re-sort H; H keeps the fuzzy order. tau re-chosen on each dev split.
| | tau | nDCG@10 | Dense | run-4 door |
|---|---|---|---|---|
| Quora | 0.98 | 0.8738 | 0.8755 | 0.863 |
| NFCorpus | 0.30 | 0.3200 (exact set for 239 of 323) | 0.3167 | - |
[I] The posed-count ordering inside the exact set hurts: on Quora's exact queries it drops 0.9354 (posed off) to 0.9044.
The post-hoc Quora number is still below Dense; the post-hoc NFCorpus number is above Dense and our BM25, but this is not a pre-registered
bar and should not be read as a win.

### 12.6 Limits and notes
* LIMIT gives no new evidence: the asking sentence reduces to the run-2 exact lookup (`."X"! ; who likes?`), so L1 only checks the plumbing.
* The rewriter has no stop-word list, so stop words become named, posed labels (e.g. `."which" : ."question" : ."should" : ."i" : ...`).
  That is a likely cause of the posed-count harm [I], not tested.
* Using the whole-question embedding as the fuzzy score, instead of the residue only, was stated in the pre-registration.
* Our NFCorpus BM25 (0.305) is below BEIR's published 0.325; same pattern as the Quora BM25 gap, still open.

## 13. Run 7: construct-then-verify asking (E0-ASK-2)

### 13.1 Plain summary
Steven's idea was: pick out the key words of a question, build the "chain" a right answer would have, and then check only the facts the
question and each document really share. The new asking language works: about 123,000 sentences and two-sentence texts were written and read back with no
error, and swapping the sides of a comma never changed the meaning. As a search method it did not work: on the fresh test set (SciFact)
it scored 0.532, below both simple word matching (0.659) and the plain meaning model (0.645), and it lost on Quora and NFCorpus too.
The checking step itself helps; the weak part is the chain that picks the candidates, which misses a quarter of the right answers
before checking even starts.

### 13.2 Setup
Pre-registration `docs/run7-preregistration.md` (commit `ca77daf`, pushed before any run 7 measurement); operators and grammar
`docs/asking-operators.md` section "Run 7" and `code/dmp_layered/ask2.py` with tests `code/tests/test_ask2.py` (commit `5bffe74`);
stop words `docs/run7-stopwords.txt` (scikit-learn 1.9.1 `ENGLISH_STOP_WORDS`, 318 words). Runner `code/run7_ctv.py` (commit `eacb748`).
Steer: Steven t1226u / t1227u (relayed). No hyperparameter was tuned: M = 100 candidates, chain 6 x 256, idf weight, all fixed in advance.
A smoke run on the SciFact **train** split (`results/run7-scifact-smoke-train.json`, nDCG@10 0.544) was seen before the test run;
nothing was changed after it. Each test split was run once. E0-ASK-1 (`ask.py`) is unchanged, so run 6 stays reproducible.

Operators from run 7 on: `.` inclusion, `!` states (certified), `?` asks (posed), `;` decidability edge, `:` relates full sentences
(A, from there follows B; ordered), `,` commutative inside a sentence (sides swap like +), `()` grouping only (**still undefined**),
`""` the empty set. Example (SciFact test):
`."carriers" , ."alcohol" , ."aldehyde" , ... , ."carries"? : ."carriers" , ."alcohol" , ... , ."c1=208" , ."c2=81" , ... , ."c6=40"?`
(question, then the constructed answer chain: the E0 keywords plus six chain codes). A checked candidate gets a stated sentence such as
`."alcohol" , ."aldehyde" , ."c1=208"!`, or `""!` when nothing is verified.

Method, in short [I]: keywords = question tokens minus the stop list; the keyword string is embedded (MiniLM) and encoded by run 4's
residual chain (a vector-quantised auto-encoder fitted on the documents); candidates = top 100 by chain-against-chain score;
each candidate's shared E0 keywords (judge-verified units) and shared chain prefix are checked; ranking = (idf sum of verified keywords,
shared stages, chain score as the last tie-break).

### 13.3 Bars (test splits; nDCG@10)
| Bar | Result | Numbers |
|---|---|---|
| P1 parser round trip, comma swap | **PASS** | 0 violations: 16,756 `Q? : A?` texts (SciFact test + train, NFCorpus test + dev, Quora test + dev) and 106,230 stated overlap sentences (top 10 of every test question); 8 unit tests ok |
| S1 (no harm) SciFact >= our BM25 | **FAIL** | 0.5324 vs 0.6588 |
| S2 (win) SciFact > our Dense | **FAIL** | 0.5324 vs 0.6451 |
| Quora > Dense 0.8755 (secondary) | **FAIL** | 0.5112; run 6 0.8686; our BM25 0.7276 |
| NFCorpus > Dense 0.3167 (secondary) | **FAIL** | 0.2532; run 6 0.3164; our BM25 0.3054 |

Our SciFact baselines: Dense 0.6451, BM25 0.6588. Recall@100: run 7 0.748, Dense 0.925, BM25 0.889.

### 13.4 Diagnostic arms (pre-registered, no bars)
| Arm (nDCG@10 / Recall@100) | SciFact | NFCorpus | Quora |
|---|---|---|---|
| **Run 7 (primary)** | 0.532 / 0.748 | 0.253 / 0.238 | 0.511 / 0.632 |
| (i) chain score only, no check | 0.286 / 0.748 | 0.190 / 0.238 | 0.240 / 0.632 |
| (ii) keyword vector against document chains, no check | 0.374 / 0.839 | 0.247 / 0.272 | 0.347 / 0.809 |
| (iii) check labels only (no shared-stage key) | 0.533 / 0.748 | 0.255 / 0.238 | 0.513 / 0.632 |
| (iv) Dense candidates + the same check | 0.657 / 0.925 | 0.322 / 0.312 | 0.751 / 0.994 |
| (v) Dense on the keyword string (exact vectors) | 0.651 / 0.921 | 0.311 / 0.308 | 0.781 / 0.974 |
| Dense (whole question) | 0.645 / 0.925 | 0.317 / 0.311 | 0.876 / 0.994 |

Share of questions where at least one candidate has a verified keyword: SciFact 99.7 %, NFCorpus 84.2 %, Quora 99.1 %.
Shared chain stages of the top document: mostly 0 or 1 (SciFact 0: 119, 1: 142 of 300).

### 13.5 Latency (per test question, median / p95, 4 threads, shared box)
| | Check + rank (chain match over the corpus, verify, render, parse) | Keywords + chain encode | MiniLM encode, batch 1 |
|---|---|---|---|
| SciFact (5,183 docs) | 0.59 / 0.86 ms | 0.44 / 0.71 ms | 5.1 / 7.6 ms |
| NFCorpus (3,633 docs) | 0.38 / 0.52 ms | 0.43 / 0.61 ms | 4.2 / 6.2 ms |
| Quora (522,931 docs) | 10.2 / 11.3 ms | 0.41 / 0.61 ms (1,000 q) | 4.2 / 6.3 ms (1,000 q) |

### 13.6 What this means (interpretation [I])
* The check works; the chain does not. Checking the shared facts lifts the chain's own order a lot (SciFact 0.286 -> 0.532), but the
  chain-against-chain match picks poor candidates: it misses about a quarter of SciFact's answers in its top 100 (0.748 vs Dense 0.925).
  Two quantisations (question and document, 6 x 256 codes for 384 numbers) lose too much; the exact keyword vector against the same
  document chains already does better (0.374), and against exact document vectors far better (0.651).
* The shared-stage key barely matters (iii is within 0.002 of run 7): most top documents share 0 or 1 stages with the constructed chain.
* Arm (iv), the same check over Dense's candidates, is the best DMP arm: above Dense on SciFact (0.657 vs 0.645) and NFCorpus
  (0.322 vs 0.317), but below BM25 on SciFact (0.659) and well below Dense on Quora (0.751). It was pre-registered as a diagnostic, not
  as the method, so it is **not** a pass; a run that makes it the method needs its own pre-registration and another fresh set (FiQA or ArguAna).
* Quora: dropping stop words alone costs about 0.09 (Dense on keywords 0.781 vs 0.876); in paraphrase questions "how", "why" and "not"
  carry meaning. Predictions held: P1 pass, S2 fail, Quora clearly below Dense; S1 was "uncertain" and failed; NFCorpus came out below
  our BM25, not near it.
* The Rust vII codec was not used: the chain codes are 6 bytes per document and need no packing.
* Caches created by this run (`cache/run7/`, the SciFact zip) were deleted after the run; they rebuild from the runner. The unzipped
  SciFact data stays in `cache/beir/scifact/` (8 MB, not committed; licence not checked here).

## 14. Run 8: answer-first storage (ingest-time sorting), FiQA and ArguAna

Pre-registration: `docs/run8-preregistration.md` (commit `eb4c9d4`, before any measurement). Code: `code/run8_answer_first.py` (commit `5dac540`),
post hoc arm `code/run8_posthoc_hybrid.py`. Results: `results/run8-{dev,config,fiqa,arguana,ingest-*}.json`, `results/run8-posthoc-hybrid-*.json`.

### 14.1 Plain summary
Idea (Steven, 2026-12-10): sort the facts once when a document comes in, instead of squeezing every question at query time (run 7's mistake).
So every document is stored as an answer-first record in the D6 operator grammar: first a head that states its most telling labels, then
`:` and one stated sentence per sentence of the text. A question then keeps all its words (no stop-word removal), Dense proposes 100 candidates,
and each candidate is checked against its stored record; the check score is added to the Dense score with a weight chosen on dev data only.
**Result: both pre-registered wins passed.** FiQA 0.4108 vs Dense 0.3687 (+0.042) and ArguAna 0.5193 vs Dense 0.5041 (+0.015), with 0 store
violations. **But most of the gain comes from the check itself, not from the ingest-time sorting:** the same check done at query time with
nothing but each document's word set (A3) scores 0.4161 on FiQA (R8 is 0.005 lower, not significant) and 0.5094 on ArguAna (R8 is 0.010 higher,
significant). And a plain Dense + BM25 mix, added afterwards as a post hoc arm, lands in the same place (FiQA 0.4130, ArguAna 0.5117).
Honest verdict: checking Dense's candidates against stored facts clearly helps, answer-first storage adds a small, set-dependent extra
(about +0.01 on ArguAna, nothing on FiQA), and "answer-first beats a standard hybrid" is **not shown**.

### 14.2 Results (test splits, run once; nDCG@10, same MiniLM, same evaluation code)
| Arm | FiQA (648 q) | ArguAna (1,406 q) |
|---|---|---|
| BM25 | 0.2309 | 0.3275 |
| Dense (MiniLM) | 0.3687 | 0.5041 |
| A2 run-7 side arm (query-time, stop words removed, lexicographic) | 0.2972 | 0.3547 |
| A3 query-time fusion (word-set check, question words kept) | **0.4161** | 0.5094 |
| **R8 answer-first records (VHS, K=16, lambda 0.4)** | 0.4108 | **0.5193** |
| *post hoc:* Dense + BM25 (lambda 0.2) | 0.4130 | 0.5117 |

| Bar (pre-registered) | FiQA | ArguAna |
|---|---|---|
| R1 store/parser: 0 violations (K=8 and K=16 stores, every record; every question text) | **PASS** (0 of 57,638 x 2 records; 0 of 648 questions) | **PASS** (0 of 8,674 x 2; 0 of 1,406) |
| R2 / R3 win: R8 > Dense | **PASS** (+0.0422, 95 % interval 0.029 to 0.055) | **PASS** (+0.0152, 0.010 to 0.020) |

Reported, not bars (paired bootstrap, 10,000 resamples, seed 8; R8 minus the other arm, nDCG@10):
| R8 minus | FiQA | ArguAna |
|---|---|---|
| Dense | +0.042 [0.029, 0.055] | +0.015 [0.010, 0.020] |
| A2 run-7 side arm | +0.114 [0.094, 0.134] | +0.165 [0.146, 0.183] |
| A3 query-time fusion | -0.005 [-0.013, 0.002] | +0.010 [0.007, 0.013] |
| BM25 | +0.180 [0.157, 0.203] | +0.192 [0.174, 0.210] |
| *post hoc* Dense + BM25 | -0.002 [-0.009, 0.005] | +0.008 [-0.0003, 0.016] |

Verdict rule (fixed before running): "yes, answer-first storage helps" needs R2 and R3 and R8 > A3 and R8 > A2 on **both** sets. R8 > A3 fails on FiQA,
so the verdict is **partly / not shown**: the win over Dense is real on both sets, the extra over a query-time check exists on ArguAna only.
Recall@100 is Dense's by construction (FiQA 0.7061, ArguAna 0.9772); all gains are reordering inside Dense's top 100.

### 14.3 Setup
* **Data** (new to the project): FiQA-2018 (57,638 documents; test 648 questions; dev 500) and ArguAna (8,674 documents; test 1,406 questions, no dev).
  The BEIR server was not reachable from this box (TLS error), so the files come from the Hugging Face hub (`mteb/fiqa`, `mteb/arguana`, `BeIR/*-qrels`);
  counts match BEIR. Not committed (`cache/beir/`), licences not checked. SciDocs fallback not needed.
* **Ingest** (once per document): E0 units as in runs 3 to 7 (FiQA 4,845,309 judge-verified "DOC mentions TERM" units). Sentences split at `.`, `!`, `?` plus
  whitespace and at line breaks. Record: `HEAD! : S1! : S2! ...`; HEAD = the K labels of highest tf x idf (K = 8 or 16, ties by label);
  Si = all distinct tokens of sentence i, stop words kept. Written to a gzip store; retrieval uses only what is **parsed back from the store file**.
  Example (ArguAna document 1, start): `."meat" , ."vegetarian" , ."livestock" , ."animals" , ."eating" , ."eat" , ."sourced" , ."food"! : ."animals" , ."environment" , ...`.
  The chain codes of run 7 are not stored (their shared-stage key barely mattered). Meta-facts here are the head and the sentence structure only.
* **Asking**: question tokens with question words kept are the posed labels (residue after `;` = tokens absent from the corpus). Dense top-100 (MiniLM, exact);
  V = idf-weighted share of the question's labels the document holds, H = the same for the head, S = the same for the best single stored sentence.
  Score = cosine + lambda x (aV V + aH H + aS S). On ArguAna the query's own document is removed from every arm (BEIR's identical-id rule); FiQA has none.
* **Rule selection on dev only**: grid of 6 mixes x lambda {0.02 .. 0.8} x K (54 configurations); mean gain over Dense on SciFact train, NFCorpus dev and FiQA dev
  (dev Dense 0.6602 / 0.3024 / 0.3881). Chosen **VHS, K = 16, lambda = 0.4** (mean dev gain +0.0375); query-time-only A3: **V, lambda = 0.2** (+0.0350).
  Both were committed in `results/run8-config.json` (commit `5dac540`) before the first test question; the test mode refuses to start otherwise.
  ArguAna has no dev split, so its rule is transferred from the three other sets.
* **Ablation at the chosen lambda and K** (test, not used for any choice): V only / H only / S only = FiQA 0.4138 / 0.3751 / 0.3960, ArguAna 0.5106 / 0.5210 / 0.5164.
  On FiQA the word-set check carries nearly everything and the head alone adds almost nothing; on ArguAna the head alone is the best single part, but all three are within 0.011 of each other.
* **Post hoc arm** (written after the test numbers were seen; lambda again chosen on the same dev sets only, 0.2, committed before its test run, commit `6640f91`):
  Dense + BM25 where BM25 comes from the same Dense top-100, divided by its maximum. It is **not** a bar and was not pre-registered.

### 14.4 Cost
| | FiQA | ArguAna |
|---|---|---|
| Store, plain text per K | 80.6 MB (corpus text 47.0 MB) | 15.4 MB (9.7 MB) |
| Store, gzip per K | 21.7 MB | 3.9 MB |
| Record build | 9.2 s (E0 units 30 s) | not timed separately (store already built when the test ran) |
| Parse-back + checks of the whole store, 6 processes | 4.3 s | 0.9 s |
| Fusion step per question, median / p95 (incl. both stores) | 0.62 / 0.71 ms | 0.68 / 0.83 ms |
MiniLM encoding and the Dense search are as in Dense and excluded. Two stores (K = 8 and 16) were built because K was a grid value; the chosen rule needs only K = 16 (and V and S come from either).

### 14.5 What this means (interpretation [I])
* The gain over Dense is real and comes from putting **exact word evidence back** next to a vector that cannot see exact words; run 7's side arm
  already pointed there but threw it away by removing question words and by sorting on the check first, which on these sets is far worse than Dense
  (A2: 0.297 and 0.355). Fusing the check with the Dense score, with question words kept, is what works.
* What the ingest-time sorting adds beyond that is small: +0.010 on ArguAna (interval excludes 0), -0.005 on FiQA (does not). Against the plain Dense + BM25 mix
  the difference is -0.002 and +0.008, both intervals include 0 (ArguAna just barely). So with this evidence the claim "answer-first storage helps" is **not established**;
  the claim "a verified overlap check over Dense candidates helps" is.
* The head is a keyword salience list (tf x idf), not a semantic answer; the sentence records are word sets. A richer answer-first record (checked
  relations, not only word sets) was not tried and would need its own pre-registration. The record format itself works: 0 violations, 6 s to parse back 80 MB.
* Predictions vs outcome: R1 pass: right. "R8 within +-0.01 of Dense on FiQA": wrong (+0.042). ArguAna "coin flip": passed. "R8 and A3 within 0.005": right on FiQA
  (-0.005), wrong on ArguAna (+0.010). "A gain above +0.02 on both sets would surprise me": FiQA yes, ArguAna no. Dense numbers match public MiniLM-L6 values (FiQA 0.369, ArguAna 0.50).
* Limits: two test sets, one model; ArguAna's rule was not tuned on ArguAna (a transfer); the grid was searched on three small dev sets; SciFact train and
  NFCorpus dev were used before for other purposes in this project. Caches of this run (`cache/run8/`, about 0.4 GB) are rebuildable and not committed.

## 15. Run 9: meaning under the LIMIT structure (LIMIT-small-synonyms), E0 + resolver

Pre-registration: `docs/run9-preregistration.md` (commit `f360594`, amendment 1 `f09cdab`: full data hashes; both before any measurement). Runner
`code/run9_synonyms.py` (commit `70b7cef`; selftest on a synthetic 4-document corpus only). Results `results/run9-synonyms.json`, log `logs/run9-synonyms.log`.
Council round 4 (Moin, Claude Opus 5.5, Gemini 4 Neon) shaped the plan: `docs/council/2026-12-10-round4-limit.md`.

### 15.1 Plain summary
Open step O1 was the paper's synonym version of LIMIT-small, which we thought was not published. It is: Hugging Face
`orionweller/LIMIT-small-synonyms` (revision `40a016fc`, cc-by-4.0): the same 46 people and the same 1,000 questions, but every liked thing
in the documents is renamed ("Quokkas" becomes "Short-tailed wallabies"). As expected, exact matching collapses: BM25 falls from 0.992 to 0.108
(R@2), the exact E0 lookup A1 from 1.000 to 0.045. The DMP design (find the stored label nearest to the question, then return the documents that
verifiably hold that label) keeps 0.303, well above BM25 and above a single sentence vector (0.086). **But it is exactly clause matching**: the
plain "best matching item per document" method gives the same ranking for every one of the 1,000 questions. The stored label sets are perfect
(0.999 when the right label is given), so the whole loss is the encoder that has to know that "Chaturanga" is chess: it picks the right label for
27 % of the questions. The one place the store helps is a question with "but not": the exact set difference beats the soft score difference by
0.036 (interval excludes 0; replicated with a second encoder). This run tests meaning under LIMIT's structure; at 46 documents it says nothing
about the single-vector capacity bound.

### 15.2 Results (test, every set run once; Recall@2 on S, O, T; Recall@1 on C, one relevant document each)
| Arm | S synonyms | O original | T reworded | C-and (R@1) | C-not (R@1) |
|---|---|---|---|---|---|
| BM25 | 0.108 | 0.992 | 0.091 | 0.096 | 0.030 |
| Dense MiniLM (one vector each) | 0.086 | 0.162 | 0.088 | 0.048 | 0.028 |
| Dense bge-small | 0.069 | 0.096 | 0.068 | 0.036 | 0.034 |
| MaxSim MiniLM (clause matching; parsed sum / difference on C) | 0.303 | 0.999 | 0.305 | 0.302 | 0.168 |
| MaxSim bge | 0.298 | 0.998 | 0.277 | 0.284 | 0.156 |
| B5 MiniLM (BM25 + the resolver's label) | 0.301 | 0.991 | 0.283 | 0.198 | 0.102 |
| A1 exact E0 lookup | 0.045 | 1.000 | - | - | - |
| **D2 MiniLM (E0 + resolver)** | **0.303** | **0.999** | **0.305** | **0.302** | **0.204** |
| D2 bge | 0.298 | 0.998 | 0.277 | 0.284 | 0.198 |
| D2 oracle (perfect resolver; diagnostic) | 0.999 | 1.000 | 0.999 | 1.000 | 1.000 |
| D2 shuffled (label sets permuted; sanity) | 0.050 | 0.070 | 0.050 | 0.280 | 0.014 |
| MaxSim / D2 MiniLM, generic clauses (template-free) | 0.295 / 0.295 | 0.993 / 0.993 | 0.298 / 0.298 | 0.286 / 0.286 | 0.164 / 0.194 |

Diagnostics (use qrels, no bar): resolver top-1 accuracy MiniLM S 27.3 %, T 27.2 %, O 99.9 % (bge 26.5 / 24.3 / 99.7 %); on C the exact set of the two
resolved labels equals the relevant document for 8.2 % (and) and 8.6 % (not). D2 and MaxSim differ in the top 2 for 0 of 1,000 queries on S, O and T, 0 of 500 on C-and, 277 of 500 on C-not.
The grammar read every synonym document (0 OPEN spans); the oracle could not resolve 1 query (attribute missing from the alignment map). Sets C
are built from the original qrels with seed 9 (pair hashes `81e8dd97c245...` and `3ed793d0c8dd...` in the JSON). Run time about 2 min 15 s in total (shared box).

| Bar (pre-registered; MiniLM; "beats" = higher and paired 95 % interval excludes 0) | Result | D2 minus the best other arm |
|---|---|---|
| M1 meaning survives synonyms: S, D2 > max(BM25, Dense) | **PASS** | +0.196 [0.168, 0.223] vs BM25 |
| M2 E0 adds: S, D2 > max(MaxSim, B5) | **FAIL** | 0.000 [0, 0] vs MaxSim (identical); vs B5 +0.002 [-0.003, 0.007] |
| M3 composition, C-and: D2 > max(MaxSim, B5, Dense, BM25) | **FAIL** | 0.000 [0, 0] vs MaxSim (identical) |
| M3 composition, C-not | **PASS** | +0.036 [0.014, 0.058] vs MaxSim (bge: +0.042 [0.022, 0.064]) |
| M4 query rewording, T: D2 > max(BM25, Dense) | **PASS** | +0.214 [0.188, 0.241] vs BM25 |
| Sanity: A1 <= 0.05 on S and >= 0.99 on O | **PASS** | 0.045 / 1.000 |
| Sanity: D2-shuffled at least 0.5 below D2 on S | **FAIL as written** | 0.253 below (83 % of D2's score). The threshold assumed D2 >= 0.55; D2 itself is 0.303 |

### 15.3 What this means (interpretation [I])
* **Synonyms break every exact arm, as the paper says.** BM25 loses 89.2 % of its R@2 (0.992 -> 0.108), in line with the paper's "drops more than 89%"
  (we did not check which metric the paper used for that figure). A1 and the vBox identity idea go with it. Section 5's warning holds: their 1.000 was LIMIT's construction.
* **The single-vector limit is visible even at 46 documents with the same encoder**: on the original set Dense MiniLM gets 0.162 and clause matching 0.999.
  The escape comes from one vector per item, not from E0.
* **On single-attribute questions E0 + resolver is clause MaxSim.** This was stated in advance as an identity (Neon) and holds for all 1,000 queries:
  the documents holding the nearest label are exactly the documents whose best item has the highest score. B5 (the same label fed to BM25) also ties on S.
  Failure rule from the pre-registration: "on single-attribute queries E0 reduces to clause MaxSim / to its resolver". It does.
* **The bottleneck is the resolver, not the store.** With the right label the store gives 0.999; MiniLM and bge both find the right label for about a quarter
  of the questions. A second encoder of the same size does not help (0.298).
* **Negation is the one place the hard set helps** (C-not, our construction): exact set difference beats the score difference m(X) - m(Y) by 0.036 (MiniLM) and
  0.042 (bge). Conjunction does not (identical, like the single case). Caveat: m(X) - m(Y) is the simplest soft baseline; a tuned soft rule might close
  the gap, and that was not tried.
* **The shuffled sanity bar failed as written**, but for a reason in the bar, not in the store: shuffling drops D2 from 0.303 to 0.050 (near random 0.04);
  the 0.5 margin was set on a predicted D2 of 0.5-0.8. On C-and shuffling hardly matters (0.280 vs 0.302) because a shuffled intersection is almost always
  empty, so D2 falls back to MaxSim.
* Predictions: right: BM25 and A1 near 0, Dense below 0.3, M1 pass, M2 fail by the identity, C-and tie, D2-oracle near 1. Wrong: D2 0.5-0.8 (0.303),
  "bge higher" (not), "M4 smaller margin than S" (slightly larger). C-not was 50/50 and passed.
* **Not tested here**: the capacity bound together with meaning (needs a synonym map for all 1,848 attributes of full LIMIT; the published map covers 57.2 %
  of the item slots), a stronger resolver (larger encoder, cross-encoder, or a frozen LLM label linker), natural (not template) paraphrases, a tuned soft
  negation baseline.

### 15.4 Open steps
* **O9.1** Pre-register a stronger resolver on S (one larger open encoder and one cross-encoder over (question, label) pairs), keeping D2-oracle as the ceiling.
  This is where the 0.70 gap sits.
* **O9.2** A full-coverage synonym map for full LIMIT (frozen before any measurement, source named) to test capacity and meaning at 50,000 documents.
* **O9.3** A stronger soft negation baseline before claiming the C-not gain for the store.
* Reproduce: download the four files of `orionweller/LIMIT-small-synonyms` at revision `40a016fc90bda0006e608aee5ddd37bab0907d0a` into
  `cache/limit-small-synonyms/`, then `python code/run9_synonyms.py selftest && python code/run9_synonyms.py test` (CPU environment of section 7).


## 16. Run 10: OEWN meaning neighbourhoods, judge, abstain: stopped at sanity bar Z1 (judge self-check failed); no arm was scored

Pre-registration: `docs/run10-preregistration.md` (v2, merged in PR #2, commit `c05234a`; v1 `738a2e6`). Runner `code/run10_arms.py` (commit `040b810`, committed before the judge self-check and before any scoring).
Results: `results/run10-selfcheck.json`. Leakage: `results/run10-leakage.json`. Council round 8 (critique of the plan): `docs/council/2026-12-10-round8-limit-run10-prereg.md`. No council review of a result (there is none).

> **Note added before any judge-free scoring (2026-12-10):** after the Z1 judge failure the run is resumed for the **judge-free arms only** (SN, XE, XE-abs, N0, ORACLE, SHUF), exactly as the frozen
> pre-registration's stop rule 2 allows ("the first violated sanity bar stops the arms that depend on it"; the judge arms JN, JN-f, J0 depend on Z1 and stay "not run"). This note is the only change made before
> that scoring. Sanity bars Z2-Z4 are checked first; if one fails, stop. No tuning beyond SN on `tune.jsonl`. No paper claim.

### 16.1 Plain summary
Everything for run 10 is built and frozen, but the run **stops at its first sanity bar and no arm has a number**. The few-shot judge had to answer 20 of 24 hand-written
"same thing?" questions with confidence (answer-yes at 0.75 or more, answer-no at 0.25 or less). The first judge, Qwen2.5-1.5B-Instruct, got **19 of 24** (Wilson 95 % interval 0.60 to 0.91).
The second and last judge in the pre-registered ladder, SmolLM2-1.7B-Instruct, got **7 of 24** (0.15 to 0.49). By the pre-registration, the judge arms (JN, JN-f, J0) stop here; by the instruction for this
step (any failed bar stops the run, no fixes), nothing else was scored either: no judge cache, no soft-negation tuning, no cross-encoder arm, no intervals. This is a result about the judge, not about the idea.

### 16.2 What was measured before the stop (no retrieval, no qrels)
* **Method of the synonyms:** Gemini 2.5 Pro (arXiv 2508.21038, section 5.2: scientific names, similar meanings, hypernyms if necessary; footnote 9: lexical overlap not fully removed). Prompt not stated; no code or data in `google-deepmind/limit`; not on the HF card.
* **Leakage of OEWN 2025 into LIMIT's renamings (1,066 distinct pairs):** strict: synonym 10.8 %, direct hypernym/hyponym 12.2 %, other direct 0.5 %; **synonym or direct 23.5 %**; with 2-step links **27.4 %**. Relaxed (head-word fallback): 30.8 % and 38.7 %. Shuffled null about 0.1 % (strict).
* **The U-stratum caveat (still applies if the run is resumed):** of the 276 eval queries in the unlinked stratum U only 10 have all four phrases found in OEWN; 266 contain a phrase OEWN lacks. On U an OEWN neighbourhood is therefore almost silent by construction, so P1, P2a and P2b on U are mostly a test of judge + resolver without OEWN, and the experiment cannot separate OEWN knowledge from knowledge shared with Gemini (pre-registration, leakage point 3).
* **Design numbers computed without any judge call (no qrels):** 1,000 distinct attributes; OEWN core hits for 184 of them on S (18.4 %) and for all 1,000 on the original corpus O (verbatim labels); the judge arms would need 23,411 distinct (attribute, label) calls; at the self-check speed of 0.41 s per call that is about 2.7 h, inside the 8 h budget.

### 16.3 Z1: judge self-check (24 pairs written by hand, none from LIMIT; correct = p_yes >= 0.75 for Yes items, <= 0.25 for No items)
| Judge | Correct | Wilson 95 % | Pass (>= 20) | s per call |
|---|---|---|---|---|
| Qwen2.5-1.5B-Instruct (rev `989aa79`) | 19 / 24 | 0.60 to 0.91 | **no** | 0.41 |
| SmolLM2-1.7B-Instruct (rev `31b70e2`) | 7 / 24 | 0.15 to 0.49 | **no** | 0.52 |

Qwen2.5-1.5B item by item (the five misses are the point):
| A | B | gold | p_yes | |
|---|---|---|---|---|
| Bicycles | Bikes | Yes | 0.973 | ok |
| Puppies | Young dogs | Yes | 0.999 | ok |
| Hot-air ballooning | Ballooning in a hot-air balloon | Yes | 0.758 | ok |
| Scallions | Spring onions | Yes | 0.975 | ok |
| Lobsters | Homarus | Yes | 0.960 | ok |
| Trousers | Pants | Yes | 0.999 | ok |
| Ice hockey | Hockey on ice | Yes | 0.989 | ok |
| Humpback whales | Megaptera novaeangliae | Yes | 0.994 | ok |
| Waffle irons | Waffle makers | Yes | 0.962 | ok |
| Sailing | Yachting | Yes | 0.326 | **wrong** |
| Laptops | Notebook computers | Yes | 0.994 | ok |
| Dinghy sailing | Sailing small boats | Yes | 0.986 | ok |
| Ski jumping | Bobsledding | No | 0.006 | ok |
| Pianos | Keyboard instruments | No | 0.935 | **wrong** |
| Wolves | Foxes | No | 0.019 | ok |
| Oranges | Citrus fruits | No | 0.832 | **wrong** |
| Tennis | Racquet sports | No | 0.568 | **wrong** |
| Brooks | Reservoirs | No | 0.013 | ok |
| Butter | Margarine | No | 0.150 | ok |
| Cathedrals | Churches | No | 0.878 | **wrong** |
| Hollyhocks | Delphiniums | No | 0.034 | ok |
| Trains | Buses | No | 0.014 | ok |
| Pinochle | Whist | No | 0.051 | ok |
| Beer | Wine | No | 0.010 | ok |

Reading [I]: Qwen's errors are the ones the pre-registration worried about: it says "Yes" to broader/narrower pairs (Pianos / Keyboard instruments 0.94, Cathedrals / Churches 0.88, Oranges / Citrus fruits 0.83, Tennis / Racquet sports 0.57, the last in the abstain zone, so wrong under the rule) and it misses one true synonym (Sailing / Yachting 0.33).
It is exactly the near-miss class the neighbourhood idea needs a judge for. SmolLM2 put almost every pair between 0.3 and 0.6, which looks like no usable signal at these thresholds; I did **not** investigate why (a prompt/format mismatch is possible), because the rule is no fixes after a failed bar.
The judge code itself was checked before the self-check against a full uncached forward pass on made-up pairs that are not self-check items (`judgetest`: cached and full-forward p_yes agree to 1e-5; cross-encoder scores lie in [0, 1]).

### 16.4 Deviations from the pre-registration and additions (all declared)
* Added a code-correctness stage `judgetest` (made-up pairs, no LIMIT data) before the self-check. It scores nothing.
* **Stricter than the pre-registration:** the pre-registration's stop rule 2 stops "the arms that depend on" a failed bar (the judge arms); I stopped everything because this step's instruction was "if any bar fails, stop". The judge-free arms (SN tuned soft negation, XE, XE-abs, N0, ORACLE, SHUF) do not depend on Z1 and are not run.
* No other deviation. Nothing was tuned, re-run or changed after the failure. No council call was made in this step.

### 16.5 Open steps (decisions for Steven; each would need an amendment committed before any scoring, and the run would then be labelled exploratory)
* **R1** Run only the judge-free arms (SN, XE, XE-abs, N0, ORACLE, SHUF) as the pre-registration's own rule 2 allows. This answers "does a tuned soft-negation baseline already match the stored-set difference" and "which cross-encoder variant resolves best", but not the neighbourhood idea.
* **R2** Replace the judge by a stronger one. Qwen2.5-7B-Instruct (Apache-2.0) needs about 15 GB in bf16, which does not fit this box's 15 GB RAM; a quantised run needs a new dependency and a new self-check. Not attempted.
* **R3** Drop the judge and test OEWN neighbourhoods with abstain only (N0 in the pre-registration) against SN and XE-abs; the self-check shows the hard cases (near-misses) are where a small judge fails.
* **R4** Leave LIMIT as it is. The answer from this step is "no usable cheap judge yet", which is itself informative; the "let it cook" pace stands.

### 16.6 Judge-free arms of run 10 (frozen stop rule 2, after the Z1 judge failure), run once
Note committed before this scoring: `6a74453` (above). Runner: the committed `code/run10_arms.py` (unchanged), driven through a runtime shim `code/run10_judgefree_shim.py`
that only supplies "no judge exists" (a default-0 judge cache; a missing judge-cache file) and lets the code continue past the phase-A stop **only** when the failing entries are Z1 and the judge arm J0.
Results: `results/run10-results.json`, `results/run10-perquery.json.gz`; post-hoc comparisons `results/run10-judgefree-comparisons.json` (script `code/run10_judgefree_compare.py`).
The judge arms JN, JN-f, J0 stay **"not run"**. The runner computed them from the default-0 cache, so their numbers in the results file are artefacts and are not reported. No paper claim.

**Sanity bars (phase A, checked before any arm result was read)**
| Bar | Value | Result |
|---|---|---|
| Z1 judge self-check | 19/24 and 7/24 (bar 20) | failed earlier (judge arms not run) |
| Z2 oracle R@1 on S eval | 1.000 (bar ≥ 0.99) | pass |
| Z3 exact-string resolver R@1 on O | 1.000 (bar ≥ 0.99) | pass |
| Z3 resolver X-part accuracy on O: N0 / XE / XE-abs | 1.000 / 1.000 / 1.000 (bar ≥ 0.95) | pass |
| Z4a shuffled, random fallback, 20 permutations | mean 0.0216, max 0.033 (bar ≤ 0.06) | pass |
| Z4b SN − SHUF (reported, not a defect trigger) | +0.196, 95 % [0.169, 0.223] | pass |

**SN tuning (tune.jsonl only, S corpus):** the frozen setting is linear, λ = 0.25 (tune R@1 0.223; untuned λ = 1: 0.200). The gate family never beat 0.163.

**R@1 on the eval set, synonym corpus S (1,000 queries; U = 276, L = 724)**
| Arm | all | U | L |
|---|---|---|---|
| SN (tuned, λ = 0.25) | 0.226 | 0.156 | 0.253 |
| SN-untuned (λ = 1) | 0.186 | 0.123 | 0.210 |
| N0 (OEWN core hits only, else abstain) | 0.262 | 0.145 | 0.307 |
| XE (cross-encoder, forced) | 0.168 | 0.130 | 0.182 |
| XE-abs (cross-encoder, abstain < 0.75) | 0.225 | 0.156 | 0.251 |
| ORACLE (published alignment) | 1.000 | 1.000 | 1.000 |
| SHUF (permuted store, SN fallback) | 0.030 | 0.036 | 0.028 |

On the original corpus O (control, no renaming), all of SN, N0, XE, XE-abs and ORACLE are at R@1 0.999–1.000 (SHUF 0.048): the pipeline is not the limit.

**Comparisons of R@1 on S (paired bootstrap, 10,000 resamples, seed 10; 95 % intervals; cluster bootstrap by relevant document in brackets).** None of these is a pre-registered primary comparison:
the primaries P1, P2a, P2b, P3 all involve a judge arm. They are therefore **post hoc**, reported with the pre-registration's 95 % bootstrap and its "beats / tie / not shown" rule.
| Comparison | all (n = 1000) | U (n = 276) |
|---|---|---|
| N0 − SN | +0.036 [+0.020, +0.052], beats (cluster [+0.020, +0.051]) | −0.011 [−0.025, +0.000], tie |
| XE-abs − SN | −0.001 [−0.005, +0.002], tie | 0.000 [0.000, 0.000], tie |
| XE − SN | −0.058 [−0.084, −0.032], SN higher | −0.025 [−0.069, +0.014], not shown |
| N0 − XE-abs | +0.037 [+0.021, +0.053], beats | −0.011 [−0.025, +0.000], tie |
| XE-abs − XE | +0.057 [+0.031, +0.083], beats | +0.025 [−0.014, +0.069], not shown |
| ORACLE − SN (context, pre-registered as a context comparison) | +0.774 [+0.748, +0.800], beats | +0.844 [+0.801, +0.888], beats |
| SN − SHUF (Z4b) | +0.196 [+0.169, +0.223], beats | +0.120 [+0.072, +0.167], beats |
| SN − SN-untuned | +0.040 [+0.025, +0.055], beats | +0.033 [+0.011, +0.058], beats |

Judge comparisons **P1 (JN vs SN), P2a and P2b (judge vs cross-encoder), P3 (JN vs J0): not run** (Z1 failed).

**Abstain rates (resolver on the distinct X attributes of eval, S corpus; XE never abstains)**
| Arm | X part, all (n = 633) | X part, U (n = 222) | X part, L (n = 505) | Y part (n = 653) |
|---|---|---|---|---|
| N0 | 0.807 | 0.950 | 0.764 | 0.816 |
| XE-abs | 0.943 | 0.977 | 0.933 | 0.936 |
| XE | 0 | 0 | 0 | 0 |
Resolver accuracy over all (X part): N0 0.122, XE 0.209, XE-abs 0.019. Among resolved: N0 0.631, XE-abs 0.333 (XE 0.209). On U, N0 and XE-abs have resolver accuracy 0.000 for the X part.
(The single-attribute secondary set, seen data, is in `results/run10-results.json` under `secondary_single_S_seen`; not summarised here.)

**Reading [I]**
* On all 1,000 queries, the OEWN core-hit arm N0 beats the tuned soft-negation baseline SN by 0.036, but on U it is a tie (slightly lower). The gain sits in L, the stratum OEWN links: the leakage caveat applies.
* **U-stratum caveat:** of the 276 eval queries in U only 10 have all four phrases found in OEWN (266 have a phrase OEWN lacks). On U an OEWN neighbourhood is almost silent by construction (N0 abstains on 95 % of the U X-parts), so U mostly measures the fallback order (SN), and the experiment cannot separate OEWN knowledge from knowledge shared with Gemini.
* Abstaining helps the cross-encoder: XE-abs beats the forced XE on all queries (+0.057) and ties SN; the forced XE is below SN. The abstain rate of XE-abs is very high (0.94): it rarely resolves, and when it does not, the ranking is SN's.
* The store with a perfect resolver (ORACLE) reaches 1.000, far above every arm: the loss is the resolver, as in run 9. Z4b passes: the shuffled store is clearly worse than SN, so the store does work when the labels are right.
* Tuning SN on the tuning set helped (λ = 0.25 vs 1: +0.040).

**Deviations and disclosures**
1. The committed runner stops in phase A if Z1 failed. A runtime shim (not a change to `code/run10_arms.py`) let it continue because the failing entries were Z1 and Z3:J0, both judge-only. No judge-free bar failed.
2. The runner was executed three times: the first two crashed before writing any result (missing judge cache file, then a missing-file hash); the third ran once to completion. The cross-encoder was also loaded once by the second crash. No arm was scored twice.
3. The comparisons above are post hoc (see above); no primary judge comparison was computed as a result.
4. No council was consulted in this step.

## 17. Run 11: rotation-vII as a route of why-links (phase yes/no, modulus decay, "not" answered no)

Pre-registration: `docs/run11-preregistration.md` v3, frozen by the merge of PR #6 (`cf5be78`; v1 `f263c18`, v2 `1e0889f`, v3 `257966a`, all before any scoring). Definition: `docs/vII-definition-v1.md`
§8 (P6, Steven: "not" is a direct link) and §9 (Steven, 2026-12-10 16:04, verbatim: "Two parts should always be linked through a why, so the count has meaning so sky and blue through i.e. color";
"The phase should be yes/no to a relational why imo"); **the why-link reading (link = (A, why, B), phase 0 = yes, π = no) is Moin's and awaits Steven's confirmation.**
Runner `code/run11_arms.py`, committed as `8439ceb` after the freeze and before any tuning or scoring. Parameters frozen on `tune.jsonl` only: `data/run11-params.json` (`102fe33`).
Results `results/run11-results.json`, `results/run11-perquery.json.gz`, `results/run11-tune.json`; logs `logs/run11-*.log`. Council: round 10 (v1 critique, DMP rethink; `docs/dmp-rethink-2026-12-10.md`)
and round 12 (phase check of v2, Opus and Neon, two calls each; StevenHrovat/council `2026-12-10-round12-limit-run11-phase.md`). No paper claim.

### 17.1 Plain summary
Each meaning step is a why-link with a phase that answers yes (0) or no (π) and a modulus that shrinks per hop. OEWN supplies the whys ("is the same as", "is a kind of"); the query supplies its own
why, "likes"; "but not Y" is the direct link (person, likes, Y) answered no. A document's amplitude is the sum of X's best yes-route and Y's best no-route into it, so a no-link subtracts from, and on
the same document cancels, a yes-link. On the synonym corpus this reaches **R@1 0.330** on all 1,000 eval queries, against 0.262 for run 10's OEWN core-hit arm N0 and 0.226 for the tuned
baseline SN. **The whole gain is on L**, the queries whose renamings OEWN links (0.401 vs N0 0.307); on U, where OEWN is blind, RV equals N0 (0.145) and its top label is never right.
The phase does measurable work, but only as a sign: removing the no-link costs 0.020, answering it yes instead costs 0.106, and replacing the sum by a multiplicative gate costs 0.007. Decay does work
(flat moduli cost 0.031). The commitment ticks did no work (2 rank-1 changes, −0.002).

### 17.2 Sanity bars (phase A, checked before any comparison was computed): all passed
| Bar | Value | Result |
|---|---|---|
| Z5t SN tuning on tune reproduces run 10 | λ = 0.25, tune R@1 0.2233, full table equal | pass |
| Z2 ORACLE R@1 on S eval | 1.000 (bar ≥ 0.99) | pass |
| Z3 RV on O: R@1 / top-label accuracy X, Y | 1.000 / 1.000, 1.000 (bars ≥ 0.99 / ≥ 0.95) | pass |
| Z4a shuffled labels, random fallback (20 permutations) | mean 0.0216, max 0.033 (bar ≤ 0.06) | pass |
| Z5 SN, N0, ORACLE, SHUF reproduce run 10 per query (S and O) | identical, all 8 | pass |
| Z6 code check: each route's links incl. the final likes-link multiplied explicitly | 3,819 (S) / 6,524 (O) routes, max error 1.2e-16; score = Re Z exactly | pass (a code check, not evidence) |
| Z4b SN − SHUF (reported) | +0.196 [+0.169, +0.224] | pass |

### 17.3 Tuning (tune.jsonl only)
Frozen: D = 1, θ = 0.3, r_hyp = 0.5, r_not = 0.99, τ_c = 0.4 (r_syn = 0.95 fixed); RV+E r_emb = 0.5. Tune R@1 0.303 (MRR 0.417) vs SN 0.223. **Plateau:** 18 of 108 settings share the best R@1,
12 share R@1 and MRR: D ∈ {1, 2}, r_not ∈ {0.9, 0.99} and all three τ_c are indistinguishable on tune, so D, r_not's last digit and τ_c were set by the pre-registered tie order, not by data.
(With θ = 0.3 and r_hyp = 0.5 every route with more than one hop or head step has modulus ≤ 0.25 and is cut, so D = 2 cannot act.)

### 17.4 R@1 on eval, synonym corpus S (1,000 queries; U = 276, L = 724)
| Arm | all | U | L | MRR (all) |
|---|---|---|---|---|
| **RV (primary)** | **0.330** | 0.145 | **0.401** | 0.450 |
| RV-gate (multiplicative gate, no phase sum) | 0.323 | 0.145 | 0.391 | 0.446 |
| RV-phase0 (not-link answered yes; wiring check) | 0.224 | 0.127 | 0.261 | 0.375 |
| RV-noNot (no not-link) | 0.310 | 0.145 | 0.373 | 0.439 |
| RV-flatDecay (hop moduli 1) | 0.299 | 0.101 | 0.374 | 0.423 |
| RV-noTick (no commitment) | 0.332 | 0.145 | 0.403 | 0.451 |
| RV+X (flagged: one-to-one renaming, aliases, file order) | 0.331 | 0.152 | 0.399 | 0.447 |
| RV+E (flagged: adds a MiniLM link with no named why) | 0.344 | 0.159 | 0.414 | 0.457 |
| SN (run 10, reproduced) | 0.226 | 0.156 | 0.253 | 0.341 |
| N0 (run 10, reproduced) | 0.262 | 0.145 | 0.307 | 0.384 |
| ORACLE | 1.000 | 1.000 | 1.000 | 1.000 |
| SHUF | 0.030 | 0.036 | 0.028 | 0.186 |
RV's 95 % interval: all [0.301, 0.360], U [0.105, 0.188], L [0.365, 0.436]. RV+X over three stream orders: 0.331 (file), 0.337 and 0.331 (shuffles 1, 2).
On the original corpus O every arm is at 0.98–1.000 except SHUF (0.048) and RV-phase0 (0.000: a document holding both X and Y then comes first, as the wiring check expects).

### 17.5 Comparisons (paired bootstrap, 10,000 resamples, seed 11, 95 %; cluster bootstrap by relevant document in brackets)
**Primary: RV − N0 on all 1,000 queries: +0.068 [+0.050, +0.087], beats** (cluster [+0.051, +0.087], beats). Context: L +0.094 [+0.069, +0.119] beats; U 0.000 [−0.011, +0.011] tie; Uc, Um ties.
| Secondary | all | U | L |
|---|---|---|---|
| RV − SN | +0.104 [+0.082, +0.126] beats | −0.011 [−0.025, +0.000] tie | +0.148 [+0.119, +0.177] beats |
| RV-noNot − N0 (routes alone) | +0.048 [+0.031, +0.066] beats | 0.000 tie | +0.066 [+0.043, +0.090] beats |
| RV − RV-noNot (signed no-link vs none) | +0.020 [+0.011, +0.030] beats | 0.000 tie | +0.028 [+0.015, +0.041] beats |
| RV − RV-gate (phase sum vs gate) | +0.007 [+0.001, +0.013] beats (cluster [+0.001, +0.014]) | 0.000 tie | +0.010 [+0.003, +0.018] beats |
| RV − RV-phase0 (wiring) | +0.106 [+0.087, +0.126] beats | +0.018 [+0.004, +0.036] beats | +0.140 [+0.115, +0.166] beats |
| RV − RV-flatDecay (decay) | +0.031 [+0.014, +0.049] beats | +0.043 [+0.022, +0.069] beats | +0.026 [+0.004, +0.048] beats |
| RV − RV-noTick (ticks) | −0.002 [−0.005, +0.000] tie | 0.000 tie | −0.003 [−0.007, +0.000] tie |
| RV-flatDecay − RV-noTick | −0.033 [−0.050, −0.016], RV-noTick higher | −0.043, RV-noTick higher | −0.029, RV-noTick higher |
| RV+X − RV (flagged) | +0.001 [−0.009, +0.011] tie | +0.007 [0.000, +0.018] tie | −0.001 tie |
| RV+E − RV (flagged) | +0.014 [+0.006, +0.023] beats | +0.014 [+0.004, +0.029] beats | +0.014 [+0.004, +0.025] beats |
| RV+E − SN | +0.118 [+0.095, +0.141] beats | +0.004 [−0.014, +0.022] tie | +0.162 beats |
| ORACLE − RV (remaining gap) | +0.670 | +0.855 | +0.599 |
Control on O: RV − SN +0.001 (tie), RV − N0 0.000 (tie).

### 17.6 Does each part change rankings where it can act? (Lesson 4; eval S, 1,000 queries)
| Ablation | can act on | ranking changed (there) | rank 1 changed (there) |
|---|---|---|---|
| RV-gate | 347 (Y has a route) | 337 | 15: all in "X not routed, Y routed" (249 queries); 0 of 98 with both routed; 0 of 653 without a Y route |
| RV-noNot | 347 | 338 | 31: 16 of 98 (both routed), 15 of 249 (only Y routed), 0 of 653 |
| RV-phase0 | 347 | 347 | 304 (55 of 98; 249 of 249; 0 of 653) |
| RV-flatDecay | 566 (X or Y has a route) | 332 (616 overall) | 110 (211 overall) |
| RV-noTick | 523 (RV committed a phrase) | 65 | **2** |
| RV+X | 1,000 | 103 | 47 |
| RV+E | 1,000 | 435 | 61 |
RV and N0 differ at rank 1 on 165 queries. **RV − RV-noNot split by Y's resolution (post hoc, alignment used after scoring):** +0.085 on the 248 queries where RV's top label for Y is right, −0.001 on the other 752:
as round 12 predicted, the not-link pays off exactly when Y resolves (the builder put Y in the other X-holder in every query, `code/run10_make_set.py` l. 34, 50).

### 17.7 Resolver diagnostics (eval S)
RV abstains on 68.3 % of X phrases (U 85.9 %, L 61.6 %) and 65.3 % of Y phrases. Top-label accuracy over all X phrases 0.222 (U **0.000**), among resolved 0.700 (Wilson 95 % [0.648, 0.748]); Y 0.248.
Commit rate X 0.291, Y 0.313. RV-flatDecay abstains far less (X 0.397) but is right less often when it resolves (0.506). RV+E: X abstain 0.362, accuracy over all 0.362 (U 0.109), among resolved 0.567.
No route holds two no-links (count 0 by design): phase composition (no·no = yes) was outside this run.

### 17.8 What this means [I]
* The pre-registered primary holds: why-link routes with decay and a no-answered not-link beat run 10's core-hit arm by +0.068 on all queries (cluster interval also excludes 0).
  **This is OEWN knowledge that Gemini's renaming shares**, not meaning in general: the entire gain is on L; on U RV ties N0, ties SN, and never picks the right label.
* Most of the gain over N0 is the routes (one hypernym/head step at modulus 0.5, synonyms at 0.95; RV-noNot − N0 = +0.048). Decay does real work: without it, many more weak routes pass and
  precision falls (0.700 → 0.506 among resolved), costing 0.031 overall and 0.043 on U.
* The phase changes outputs, and the change helps: the signed no-link adds +0.020 over no not-link, and the additive sum beats the multiplicative gate by +0.007, all of it where X has no route but Y does
  (the no-link pushes Y's documents below the neutral ones). On the reals this phase is a sign (D6 II.0g); composition along a chain was not tested. The not-link test is bounded by Y's resolution.
* The commitment ticks, as implemented (hard top-1 selection; count not read), did no work. RV+X (one-to-one renaming, aliases) did not help either; RV+E (an encoder link without a named why) helps a
  little everywhere, including U (+0.014), but it is not a why-link.
* The ORACLE gap (0.67) remains the resolver, as in runs 9 and 10.

### 17.9 Deviations and disclosures
1. Launches (`logs/run11-launches.log`): tune once (16:23:58 CET, exit 0); a crash-only dry run of the score stage on **tune** (pre-registered, stop rule 1; Z5 compared against run 10's eval vectors is not
   applicable on tune and was bypassed in the dry run only; output discarded; exit 0); eval scored once (16:25:20 CET, HEAD `102fe33`, exit 0). No crash; nothing re-run.
2. The "RV-flatDecay − RV-noTick" row reads "not shown" in the results file's verdict field because the verdict rule only names a positive winner; the interval lies wholly below 0, so RV-noTick is higher.
3. D, τ_c and r_not (0.9 vs 0.99) sat on the tune plateau and were set by the tie order (17.3); D = 2 cannot act at the frozen θ and r_hyp.
4. Earlier, before the freeze: synthetic self-tests and mechanics/timing calls on tune that read no relevance (declared in the pre-registration). The v1 draft runner (branch `run11-code-draft`) was never used for scoring.
5. The why-link reading is Moin's; Steven has not confirmed it yet. Q2 (one-to-one renaming only as a flagged arm) was Moin's decision.

### 17.10 Open steps
* Steven: confirm or correct the why-link reading (§9 of the vII definition), and say whether a test where a no-link can sit *inside* a route (so that no·no = yes composes) is wanted, and with which why.
* U is untouched: with OEWN blind there, only a better E0 meaning embedding can move it (round 10's diagnosis). RV+E's small U gain (+0.014) is the only signal, and it uses a link without a named why.
* Ticks need something that reads the count (cross-query state) to be tested; as built they are inert.
