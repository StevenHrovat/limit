# vETM: a hub-and-spoke design around one root meaning space E0, with a .CLM file

Branch `dmp-layered` of StevenHrovat/limit. Written 2026-12-09 (Europe/Berlin), **before any run of the new arms**.
House rule: DMP {+AI}. Every claim is checked or marked; open steps are named.

Legend used in every section:
* **[S]** Steven's definition or request, quoted or closely paraphrased from this chat. The sources are the messages
  t1194u to t1205u and the steering notes relayed on 2026-12-09.
* **[I]** My interpretation. Steven should correct it where it is wrong.

## 0. The gist

The chained design of the first report failed because a single-vector door sat first and capped recall at 0.84
(DMP_REPORT.md section 5). This design replaces the chain by a **hub and spokes**:

```
                    ┌────────── spoke: grammar proposer ──── claim units ─┐
                    ├────────── spoke: clause-vector (vII) ── claim units ─┤ judge ─► E0.claims (verified units)
 query ─ compile ─► E0 registry IDs                                       │
   (controlled English → IDs)                                             ▼
                    ├────────── spoke: clause vectors, max-sim ── scores ──► hub: fuse, rank
                    ├────────── spoke: phase code (single vector) ─ scores ─► (no spoke gates another)
                    └────────── spoke: E0.claims match ─────────── scores ─►
```

* E0 is the root: a **versioned label registry** (stable IDs with canonical labels and aliases), a **controlled-English
  sentence language** whose every word slot is a registry label, and a **store of verified claim units**. [I]
* Every spoke (hyper-layer) attaches to E0 in parallel through its own vII-typed vAPI. A spoke never receives another
  spoke's output and never removes candidates for another. [S] ("attaching through a vII typed vAPI to the central
  meta-embedding", "each Hyper-Layer attaching ... to the root".)
* The .CLM file (Central Layer Mapping) lists the spokes and their maps into E0 and pins the registry by hash. E0 plus the
  .CLM is one **vETM**. [S] (names and roles); the concrete file format is [I].
* "CM" in "runs on CM as a full CMOS system" I read as the **central machine of the CMOS system**. [I] This
  experiment does not run on any CMOS implementation. It runs the vETM as plain Python on one CPU box, and nothing here
  tests the CMOS claim.

## 1. What is Steven's and what is mine

| Item | Status | Text or reading |
|---|---|---|
| One central meaning space at the root, "just like with GRH and the reals" | [S] | "one central 'meaning space' is at the root". How GRH compares to the reals is not used beyond this sentence. |
| Hyper-layers attach to E0, in parallel, each through a vII-typed vAPI | [S] | t1205u. "In parallel" and "side by side" are the paraphrase relayed by Moin. |
| E0 = "central meta-embedding / Meta-Encoding" | [S] | Realised here as registry + grammar + verified claims (symbolic) and per-spoke coordinate frames keyed by registry IDs (numeric). [I] |
| .CLM = Central Layer Mapping file; E0 + .CLM = one vETM | [S] | Format in section 4. [I] |
| CM = central machine of the CMOS system | [I] | Not confirmed by Steven. |
| GG = "the content part of any external IM, so the thing that survived rotation (in binary just dropping the leading 0), so complex multiplication with another part" | [S] | t1200u. Real-vector operationalisation (`gg.py`, GG_VERSION 2) is [I], unchanged from the first report. |
| Narrow GG channel specs for every vAPI interface | [S] | t1199u. Typed, sealed messages with exact fields, digest and TTL, checked at the sender and at the receiving gate (existing `gg.py`). |
| vII as a type | [I] | Steven's text defines no vII (first report, glossary). Here a **vII type** names what one spoke carries per item, e.g. `claim_unit`, `item_vector[64]`. |
| E0-constructive: E0 starts empty; units enter only when a judge verifies them; many proposers, one judge; link to the pequalnp "many agents, one judge" desk | [S] (request); the analogy itself is [I] | "Agents propose units, a unit is accepted only when the judge checks that it builds and proves its stated claim, resting on no gap." I mirror this as: a unit enters only if a deterministic judge finds it byte-exact against the source with no open step. The link to the Arsenal (Lean, runs without Mathlib) and the "blank approach" is **[I]**: here "blank" means E0 starts empty, nothing else. Nothing is proved in Lean. |
| Judge pattern of `raredx-check` (PASS / FAIL / OPEN; strict JSON; byte-level quotes) | [S] (reuse request) | Code adapted in `code/dmp_layered/judge.py`; origin credited in its header. |
| Label registry with stable IDs; all units and messages reference IDs only | [S] (correction 2026-12-09) | Section 2. |
| E0 as plain controlled English with a tiny exact grammar | [S] (idea); the grammar below is [I] | Section 3. |

## 2. The E0 label registry

* Entry kinds: **doc** (`LIMIT:DOC:<n>`, label = the document's name) and **attr** (`LIMIT:ATTR:<n>`, label = the exact
  attribute string). `n` counts from 1 in first-appearance order over the corpus file. [I]
* An entry holds `id`, `kind`, `label`, `aliases`, `status`. Status is one of `active`, `deprecated`, `merged`
  (with `merged_into`) and `ambiguous`. [I] The registry as a whole carries `registry_version`, `grammar`, and its SHA-256
  over canonical JSON. The .CLM pins that hash. The registry is built deterministically from the corpus by the
  registrar (`build_registry`), so anyone can rebuild it and compare hashes.
* Aliases of an attribute (built by fixed rules, before any run): its case-folded label, its normalised key (case-folded,
  every non-alphanumeric run read as one space), and that key with one trailing `s` dropped (only when the key has at
  least 4 characters and does not end in `ss`).
* **Resolution** of a term or an ID, in the order the judge uses:
  * an unknown ID: **FAIL**;
  * status `deprecated`, `merged` or `ambiguous`: **OPEN**, never PASS (an attribute is `ambiguous` when another
    attribute has the same normalised key);
  * a label match is exact and case-sensitive. An alias match is PASS only when the alias belongs to exactly one ID;
    an alias that maps to several IDs is **OPEN**.
* Messages never carry text. A claim unit carries `doc` and `attr` as registry numbers. A compiled query carries attr
  numbers. Spokes receive IDs, look the label up in the registry, render it into the canonical sentence, and encode
  that sentence with their own IM.

## 3. E0 as controlled English (grammar E0-LIMIT-1) [I]

```
sentence  ::= claim | question
claim     ::= DOC " likes " ATTR "."         one claim unit: document DOC states that its person likes ATTR
question  ::= "Who likes " ATTR "?"           one query
DOC       ::= the exact label of a registry entry of kind doc
ATTR      ::= the exact label of a registry entry of kind attr
```

Rules:
1. Parse is deterministic. A sentence that does not match, or whose slot does not resolve, or that can be read in
   two ways (a DOC label containing " likes " can split two ways), is **OPEN** with a reason. It is never guessed.
2. Claims need exact labels. A question may use an alias (case, hyphen or one plural `s`), and the parse result then
   says `via=alias`. A unique alias resolves, an ambiguous one is OPEN.
3. **Round trip.** For every sentence that parses to IDs with `via=label`: `render(parse(s)) == s`. For every ID pair:
   `parse(render(ids)) == ids`. For an alias question: `render(parse(s))` is the canonical sentence, and parsing that gives the
   same IDs again.
4. The **document grammar**, used by the grammar proposer to read the source text of a document:
   `doc_text ::= DOC " likes " list "."` with `list ::= ITEM {", " ITEM} [" and " ITEM]`. Items may themselves contain
   " and ". Splitting at the final " and " is only certain in these cases: a tail segment with exactly one " and ",
   after at least one ", ". Two cases are **OPEN** and no item of the tail is proposed: a tail with two or more
   " and ", and a list with no ", " at all but an " and " (one item "A and B" or two items "A" and "B"?).
   Items before the tail are unaffected.

This grammar is the minimum LIMIT needs. It has exactly one verb and no negation, no tense and no quantifier, so
nothing like a general plain-English language is claimed.

## 4. The .CLM format

Human-readable YAML. `code/dmp_layered/limit.clm` is a working example (LIMIT-small registry pinned by hash).

```yaml
clm_version: 1
name: limit-vetm
interpretation: "Central Layer Mapping, central machine = my reading; format is mine, not Steven's."
e0:
  registry: {file: limit-small.registry.json, registry_version: limit-e0-1, grammar: E0-LIMIT-1, sha256: <hex>}
  frames:                       # where each spoke's points live; IDs are the shared coordinates
    - {id: E0.claims, type: claim_set}                # verified (doc, attr, span) units
    - {id: E0.items,  type: point_set, dim: 64}       # clause vIIs, one point per clause, set-to-set max-sim
    - {id: E0.docs,   type: point_per_doc, dim: 512}  # phase code, one point per doc (never a gate)
hub: {combine: sum, weights: {...}, tie: corpus_order, top: 100}
layers:
  - id: grammar                 # spoke
    role: proposer
    vii_type: claim_unit
    vapi:
      card: {claim: "...", open_slot: "..."}
      emits:   {kind: claim_units, fields: {doc: int64[1], attr: int64[1], start: int64[1], end: int64[1]}}
    map: {frame: E0.claims, via: judge}
  ...
```

Checks made by the loader (`vetm.load_clm`, tested): format version; unique layer ids; every `emits` / `accepts` kind exists
in `gg.Kind`; its declared fields equal `gg.SCHEMA` (names, dtypes, rank) and GG version equals `GG_VERSION`; every `map.frame`
is declared in `e0.frames`; the registry file's SHA-256 equals the pinned hash. A layer whose vAPI contradicts the GG
spec makes the load fail.

## 5. The two parts of E0

**Symbolic part: E0-constructive (the primary arm).** E0 starts empty. Proposers (spokes) emit **claim units**
`(doc, attr, quote, start, end)` for each document. A unit is a registry-ID pair plus provenance: the byte span of the
quote in the document. The **judge** (adapted from `raredx-check`, section 6) gives each unit PASS, FAIL or OPEN. Only PASS
units enter E0.claims. FAIL and OPEN units are logged with a reason and counted, and no proposal is silently
dropped (the run asserts proposed = PASS + FAIL + OPEN per proposer). Queries are compiled into registry IDs
through the E0 grammar and carried by a GG-typed `query_ids` message. Scoring is a **set match**: document d scores 1
if E0.claims holds a verified unit `(d, attr)` for the query's attr, otherwise 0.

**Numeric part: coordinate frames.** Each numeric spoke keeps its own frame, keyed by registry IDs. The
clause-vector spoke gives each document a *set* of points (one per clause) and scores by max-sim over that set. The
phase spoke gives one point per document. Both emit `spoke_scores` messages over all documents. The hub fuses
the scores by a fixed weighted sum and breaks ties in corpus order. No spoke sees another spoke's output.

## 6. The judge (E0-constructive)

Adapted from `/workspace/raredx-check/check.py` (the pre-checker built for pequalnp-proofs #38781). Its principle is kept:
**every item gets PASS, FAIL or OPEN; nothing is assumed; missing means FAIL; unresolvable, ambiguous or obsolete
means OPEN, never PASS.** Reused: the strict JSON reader (one document, bounded size and depth, no NaN, no repeated key),
the `Item` / `Report` shape, and the byte-level quote check `quote.encode("utf-8") == passage[start:end]`. Dropped: schemas
and live resolvers for MONDO, ChEMBL and the like, and every network call. The registry is the local resolver.
`/workspace/raredx-check` itself is untouched.

Unit as strict JSON, no free text:
`{"doc": "LIMIT:DOC:12", "attr": "LIMIT:ATTR:7", "quote": "Bagels", "start": 20, "end": 26}`.

| Check | FAIL | OPEN | PASS |
|---|---|---|---|
| json / schema | not strict JSON, unknown or missing field, wrong type, id pattern wrong, `end <= start` | | |
| id (doc, attr) | unknown ID | status deprecated / merged / ambiguous | active |
| frame | passage does not begin with `<doc label> likes ` or does not end in `.` | | ok |
| quote bytes | span outside the passage, or `quote.encode() != passage[start:end]` | | equal |
| item | span is not an item of the document grammar | the span lies in a tail the grammar cannot split (rule 4) | span is an item |
| support | the quote is neither the attr label, nor `<doc label> likes <attr label>` for the first item, nor an alias of attr | alias matches but maps to several IDs | label (or unique alias) match |

Overall: FAIL if any item FAILs, else OPEN if any is OPEN, else PASS. Because the registry is built by the same grammar
that the grammar proposer uses, that proposer cannot fail the label match by construction. The checks that are
independent of it are the byte span, the frame, the item boundaries and the ID status, and the clause-vector proposer
(which guesses) is the one that can fail. Section 7 of the pre-registration adds an attack test for the judge.

## 7. The key risk: the sign-rank bound, and why this design escapes it, and what that costs

**The bound.** The paper's limit applies to retrieval where every document and every query is one point of fixed dimension d
and ranking is one dot product. If E0 held each document as one point, the bound would apply to E0 itself. This
design has no such point:
* E0.claims holds each document as a *set of IDs* (about 44 per document). Retrieval is set membership. The
  representation's size grows with the document and with the registry, so it is not a fixed-dimension embedding. (A
  bag of attribute IDs is a point in dimension |ATTR| = 1,848 on the full corpus. That is exactly the escape: the
  dimension equals the vocabulary, with a one-hot basis, and the bound is no obstacle.)
* The clause-vector frame holds each document as a set of 44 points and ranks by max-sim over the set, not by one dot product.
* The phase spoke *is* a single point per document, so the bound applies to it. It is one spoke among several, never the gate, and the
  hub never lets it exclude a document.

**What it costs. [I]**
1. **Coverage is what the proposers verified.** Meaning that no proposer can verify is not in E0. A synonym, a paraphrase or
   a new word is unresolved (OPEN) and scores 0 on the symbolic arm. The synonym version of LIMIT-small in the paper is not in this repo, so
   that case is **untested here**.
2. **It is an inverted index with IDs.** On LIMIT, every fact is an exact string in a rigidly shaped sentence, so exact
   matching is nearly sufficient. A high score therefore says little about DMP and the sign-rank limit. It says the structured benchmark
   is solved by structure, as the first report found for the vBox identity check (0.997).
3. **Storage grows with the content.** One attribute ID per unit, plus two integers per unit for provenance spans if
   the audit trail is kept. Plus the registry itself (labels and aliases), a fixed cost shared by all documents. The budget is in the
   pre-registration.
4. **A registry is governance.** IDs must stay stable, and deprecation, merging and alias collisions need handling.
   Ambiguity is deliberately OPEN. That throws away recall in exchange for never asserting an unverified claim.
5. **Everything outside the grammar is OPEN.** A document that does not read as "<name> likes <list>." contributes nothing.

## 8. Mapping of the existing code to spokes

| Spoke | Existing code reused | vII type | Frame |
|---|---|---|---|
| grammar proposer | `text`, new `e0.parse_doc` | `claim_unit` | E0.claims (through the judge) |
| clause-vector proposer | `DenseItemIM` (MiniLM + PCA r=64), clause splitter | `claim_unit` (proposed by nearest attr label) | E0.claims (through the judge) |
| clause-vector scorer | `DenseItemIM`, MW transcoder reading (max-sim, fac = clip(c,0,1)^2) | `item_vector[64]` | E0.items |
| phase scorer | `PhaseIM` (D=256) | `doc_vector[512]` | E0.docs |
| identity scorer | `IdentityIndex`, vBox closure | `closure_flag` | (E0.claims is its exact counterpart) |
| claims match | new | `claim_unit` | E0.claims |

The GG channel for numeric spokes is the existing content channel (leading phase dropped, composition by complex
multiplication). For symbolic messages the channel carries IDs and integers, which have no phase, so the GG content of such a
message is the whole message. In those arms "with GG" means that every hand-over is a sealed, twice-checked `GGMessage` of
a declared kind, and "without GG" means plain in-process calls with the same judge. That the two give the same
recall is itself a test of the channel. [I]

## 9. Not done, on purpose
* No Wikidata linking arm (the optional cross-check). It needs a live lookup for 1,848 labels, and the main run must stay
  offline and deterministic. Open step.
* No Lean, no Arsenal, no CMOS run, no semantic-paraphrase test. Open steps.
