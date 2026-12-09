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
| **vII / vIIs** | **Not defined anywhere I searched.** Case-sensitive search for `vII`, `vIIs`, `v-II` gave no hit; case-insensitive hits are all the Roman numeral VII (Part VII, BSD). | none | **My interpretation, the weakest link of this report**: a vII is one stored identity vector per item (clause) of a document, a "per-item identity instance". This makes the vII layer a clause-level multi-vector representation. Steven should replace this with his intended meaning. |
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

* **O1** Run the LIMIT-small synonym variant (paper section 5.3). This needs its data, which is not in this repository and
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
