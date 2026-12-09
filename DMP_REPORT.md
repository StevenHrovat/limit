# DMP-layered retrieval on LIMIT: an honest first test

Branch `dmp-layered` of StevenHrovat/limit (fork of google-deepmind/limit). Experimental; nothing here has been sent upstream.
Date: 2026-12-09 (Europe/Berlin). House rule: DMP {+AI}. Every claim below is checked or marked; open steps are named.

**Short verdict** (details in section 5): **Work in progress.** Glossary, implementation (with GG/vAPI interfaces) and baselines are committed; the DMP run on full LIMIT is still going.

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
| **vAPI** | "a vibe API: a card asserting its circle's closure as the next step" ... "a card with one open slot, `R136a1`; refuted by one failing step". "a card states one claim with one open slot, a named hypothesis `R136a1`, never an axiom ...; its box checks the claim at every step ...; and one failing step refutes it". Cards API: "one structure per concept"; "The slots are transparent ... Nothing is ever an axiom. The labels make the open steps and outside dependencies greppable." | gravity `docs/paper/D6/draft/01-part-I-dmp.md` l. 37; `docs/paper/D6/draft/00-abstract-introduction.md` l. 189-192; `docs/paper/D6/draft/02-part-II-machine.md` l. 223-245 | Quoted. |
| **IM wire contract** | "Changing a field, a tag or the algorithm is a contract change (C4) and a new IM version." | im `README.md` l. 27-28 | Quoted; used as the versioning rule. |
| **GG channel (as implemented)** | none in source | `code/dmp_layered/gg.py` | **My interpretation.** Every hand-over is one sealed `GGMessage` of a declared `Kind` (`QUERY_CODE`, `LEDGER`, `VBOX_SET`) with fixed field names, dtypes and ranks (`SCHEMA`), a SHA-256 digest and a TTL (doors left). Checked twice: at `seal` by the sender and at `Gate.receive` (version, kind, schema, digest, TTL). A new field means a new `GG_VERSION`. Every part carries a `VAPICard` (one claim, one named open slot, a check on every emitted message; a failing check raises `Refuted`). Each part has one command (`typing.Protocol`): `QueryEncoder.encode`, `Layer.step`, `Certifier.close`. `code/tests/test_gg.py` checks that wrong kind, expired TTL, forged payload, wrong dtype, extra field, unequal lengths and a false claim are all refused. The refactor did not change any ranking: LIMIT-small recalls are identical before and after. |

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
