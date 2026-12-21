# vETM / IM / GG Component Contracts

Status: describes `code/dmp_layered/` (vETM, GG channel v4, vII codecs, Judge, Hub).
Modeled on `gke-labs/env-rl`'s `docs/architecture.md` §Components contract style: every component states
explicitly what it **owns**, what it **calls**, and what it **must not do**, paired with executable checks in
`code/dmp_layered/contracts.py` and `code/tests/test_contracts.py`.

## Overview

```text
  Query text ──▶ Hub.compile() ──▶ E0 (Registry + Grammar)
                                      │
                             QUERY_IDS (GGMessage)
                                      │
                    ┌─────────────────┼─────────────────┐
                    ▼                 ▼                 ▼
              [Door / Gate]     [Door / Gate]     [Door / Gate]
              ClaimsSpoke       VIISpoke          PhaseSpoke / IdentitySpoke
              (VAPICard)        (VAPICard)        (VAPICard)
                    │                 │                 │
              SPOKE_SCORES      SPOKE_SCORES      SPOKE_SCORES
                    └─────────────────┼─────────────────┘
                                      ▼
                             Hub.collect() + fuse_top()
```

For E0 construction (many proposers, one judge):

```text
  Source E0 ──▶ BranchStore.fork() (all-or-nothing SnapshotTag + N isolated ProposerBranches)
  Proposer ──▶ CLAIM_UNITS ──▶ VAPICard.assert_step() ──▶ Door (vII CLAIM_CODE) ──▶ Judge.check() ──▶ E0Claims (PASS only)
```

---

## Components

### 1. E0 (`code/dmp_layered/e0.py`, `E0Claims`, `Registry`)

- **Owns**:
  - The canonical label registry (`LIMIT:DOC:<n>`, `LIMIT:ATTR:<n>`), pinned by SHA-256 in `.CLM`.
  - The controlled-English grammar (`E0-LIMIT-1`), document parsing (`parse_doc`), and round-trip query rendering (`parse_sentence`, `render_query`).
  - The verified claim set `E0Claims`, holding only Judge-`PASS` units with byte-span provenance `(start, end)` and deterministic `sha256()`.
- **Calls**: Pure local registry lookups and grammar parsing (zero network or external I/O).
- **Must not do**:
  - Must not admit `FAIL` or `OPEN` units into `E0Claims`.
  - Must not silently accept unknown or inactive registry IDs as `PASS`.
  - Must not mutate source passages.
- **Enforced by**: `E0Claims`, `build_e0` conservation assertion, `test_vetm.py`, `contracts.CONTRACTS["e0"]`.

### 2. vAPI (`code/dmp_layered/gg.py:VAPICard`, `vetm.py:CLM`, `negotiation.py`)

- **Owns**:
  - `VAPICard`: one explicit claim, one named open slot (`R136a1` hypothesis), and one predicate run on every emitted `GGMessage`.
  - Central Layer Mapping (`.CLM`) declarations binding each layer's role, `vii_type`, `codec`, accepted/emitted `Kind`s, and E0 frame.
- **Calls**: `gg.SCHEMA` validation (`validate_message_decl`, `validate_clm_strict`) and per-step card checks (`VAPICard.assert_step`).
- **Must not do**:
  - Must not treat an open slot as a proven axiom.
  - Must not silently ignore a failing step — a single failing check must raise `Refuted`.
  - Must not drift from `gg.SCHEMA` or add unknown fields without a `GG_VERSION` / `CLM_VERSION` bump.
- **Enforced by**: `verify_vapi_card_refutes_on_violation`, `validate_clm_strict`, `test_negotiation.py`, `test_contracts.py`.

### 3. Spokes (`code/dmp_layered/vetm.py:Spoke`, `ClaimsSpoke`, `VIISpoke`, `PhaseSpoke`, `IdentitySpoke`)

- **Owns**:
  - Per-layer scoring over registry documents `1..N` in its own representation (`E0.claims`, `E0.items`, `E0.docs`).
  - Its own `vii.Door` and `VAPICard`.
- **Calls**: Own `Door.receive`, `gg.seal`, and own `VAPICard.assert_step`.
- **Must not do**:
  - Must not see or depend on any other spoke's output.
  - Must not remove or gate candidates for another spoke.
  - Must not mutate the incoming `QUERY_IDS` or `GG_CODE` message.
  - Must not emit scores outside `[0, 1]` or for out-of-range document IDs.
- **Enforced by**: `verify_spoke_isolation`, `scores_in_range`, `test_contracts.py`.

### 4. GG Gate & Door (`code/dmp_layered/gg.py:Gate`, `seal`, `vii.py:Door`, `probe.py:probe_message`)

- **Owns**:
  - Double-checked message hand-over: `seal()` checks schema and computes SHA-256 at the sender; `Gate.receive()` / `Door.receive()` re-checks version, kind, schema, digest, and TTL at the receiver and returns a new message with `ttl - 1`.
  - Layer-specific vII transport encoding/decoding (`Door.send_units` / `Door.receive_units`).
- **Calls**: Pure SHA-256 hashing, numpy dtype/rank/length checks, and `XorLeadCodec`.
- **Must not do**:
  - Must not accept expired TTL (`<= 0`), wrong `GG_VERSION`, wrong `Kind`, unknown/missing fields, or tampered payloads.
  - Must not leave sealed message arrays writeable (`arr.flags.writeable` must be `False`).
  - Must not silently coerce field dtypes or drop unknown fields.
  - Read-only inspection (`probe_message`) must never decrement TTL or mutate any field.
- **Enforced by**: `verify_gate_double_check`, `test_gg.py`, `test_probe.py`, `test_negotiation.py`.

### 5. Judge (`code/dmp_layered/judge.py:Judge`, `strict`, `Report`, `probe.py:probe_unit`)

- **Owns**:
  - Deterministic `PASS` / `FAIL` / `OPEN` adjudication of claim units against source passages and the E0 `Registry`.
  - Strict JSON parsing (`strict`: byte limit, nesting depth limit, duplicate-key rejection, NaN/Infinity rejection) and UTF-8 byte-level quote/qhash verification.
- **Calls**: `e0.Registry` and `e0.parse_doc` locally (zero network calls).
- **Must not do**:
  - Must not return `PASS` for missing, unknown, inactive, ambiguous, or out-of-bounds units.
  - Must not accept unknown fields or both `quote` and `qhash` on the same unit.
  - Must not mutate source passages or registry entries.
  - Read-only probing (`probe_unit`) must never populate or mutate `judge._cache_doc` / `judge._cache`.
- **Enforced by**: `verify_judge_no_implicit_pass`, `attack_test`, `test_probe.py`, `test_contracts.py`.

### 6. Hub (`code/dmp_layered/vetm.py:Hub`, `fuse_top`, `probe.py:probe_hub`)

- **Owns**:
  - Compiling controlled-English queries to `QUERY_IDS` with round-trip verification.
  - Parallel dispatch of the same `QUERY_IDS` message to every spoke and fixed weighted-sum fusion (`fuse_top`).
- **Calls**: `e0.parse_sentence`, `e0.render_query`, each spoke's `Door`, and each spoke's `step()` / `raw()`.
- **Must not do**:
  - Must not pass one spoke's scores into another spoke.
  - Must not let one spoke eliminate candidates before another spoke scores them.
  - Must not bypass GG doors when `gg=True`.
  - Read-only probing (`probe_hub`) must never wake or call any spoke or mutate `compile_stats`.
- **Enforced by**: `verify_spoke_isolation`, `test_probe.py`, `test_contracts.py`.
