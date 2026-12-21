---
name: extend-vetm-surface
description: >-
  Guide to adding or extending a spoke, proposer, GG message kind, vII codec, or vAPI surface
  in the vETM / IM / GG codebase without breaking spoke isolation, bypassing GG doors, or
  drifting from .CLM / ServerInfo contracts.
---

# Extending the vETM / vAPI Surface

Use this checklist when adding a new spoke, proposer, GG message `Kind`, vII codec, or vAPI card
to `code/dmp_layered/`.

See [docs/ARCHITECTURE-CONTRACTS.md](../../../docs/ARCHITECTURE-CONTRACTS.md),
[docs/vETM-E0-CLM-design.md](../../../docs/vETM-E0-CLM-design.md), and
[docs/vII-definition-v1.md](../../../docs/vII-definition-v1.md) for background.

## Architecture boundaries

Keep responsibilities strictly separated across layers:

1. **E0 is the single root of meaning**: Every canonical ID (`LIMIT:DOC:<n>`, `LIMIT:ATTR:<n>`)
   lives in the SHA-256-pinned registry. Never pass free text across a GG channel when registry IDs
   or byte-span hashes belong there.
2. **Spokes are strictly isolated**: Every spoke scores documents `1..N` independently from the
   same `QUERY_IDS` (or its own `GG_CODE`). Never pass one spoke's output into another spoke,
   and never let one spoke remove candidates for another.
3. **Every hand-over crosses a double-checked GG Door**: When `gg=True`, every message is sealed
   at the sender (`gg.seal`), checked by the emitter's `VAPICard.assert_step`, and re-checked at
   the receiver's `Door.receive` / `Gate.receive`. Never bypass `Door` or mutate sealed arrays.
4. **Judge never assumes PASS**: Missing, unknown, or out-of-bounds fields yield `FAIL`;
   inactive, ambiguous, or unparseable regions yield `OPEN`, never `PASS`.
5. **Probes never wake or mutate**: Any inspection helper must follow `probe.py` — never consume
   TTL, never wake a spoke, and never populate or mutate internal caches.
6. **Fail hard on capability / schema drift**: Negotiate capabilities up front via
   `negotiation.get_server_info()` / `negotiation.negotiate()` and reject unknown fields via
   `validate_clm_strict()` / `validate_message_strict()`. Never silently fall back or half-apply.

## Step-by-step implementation checklist

### 1. Check whether a new GG `Kind` or `GG_VERSION` is needed (`code/dmp_layered/gg.py`)

- Prefer reusing an existing `Kind` (`QUERY_IDS`, `GG_CODE`, `CLAIM_UNITS`, `CLAIM_CODE`,
  `SPOKE_SCORES`) when the payload shape already fits.
- If adding a new `Kind`:
  - Add it to `Kind` and `SCHEMA` (exact field names, numpy dtypes, and 1-d ranks).
  - Add it to `EQUAL_LENGTH` if all fields must share one row count.
  - **Contract rule**: Changing or adding a field on an *existing* `Kind` requires bumping
    `GG_VERSION` — never mutate an existing schema silently.

### 2. Register the vII codec and capabilities (`code/dmp_layered/vii.py`, `negotiation.py`)

- If introducing a new vII codec (encode/decode pattern), implement it in `code/dmp_layered/vii.py`
  with a deterministic round-trip test (`smelly()` == `False`).
- Add the codec name to `vetm.CODECS` so `load_clm()`, `validate_clm_strict()`, and
  `negotiation.get_server_info()` advertise it consistently.
- If adding an optional runtime feature, publish a stable feature flag name in
  `negotiation.DEFAULT_FEATURES`. Never reuse a published flag name with a different meaning.

### 3. Declare the layer in `.CLM` (`code/dmp_layered/limit.clm`)

- Add an entry under `layers:` with:
  - unique `id`
  - `role`: `proposer` or `scorer`
  - `vii_type` and `codec`
  - `vapi.card`: explicit `claim` and named `open_slot` (`R136a1` hypothesis, never an axiom)
  - `vapi.accepts` and `vapi.emits` matching `gg.SCHEMA` and `GG_VERSION` exactly
  - `map.frame` referencing a frame declared in `e0.frames`
- Verify both `vetm.load_clm()` and `negotiation.validate_clm_strict()` pass with zero unknown fields.

### 4. Implement the Spoke or Proposer (`code/dmp_layered/vetm.py`)

- **Scorer spoke** (subclass `Spoke`):
  - Attach `self.door = Door(self.name)` and `self.card = VAPICard(...)` (using
    `scores_in_range(n_docs)` or a stricter predicate).
  - Implement `raw(self, attr: int) -> np.ndarray` (plain call, `gg=False`) and
    `step(self, q: GGMessage, gg: bool) -> GGMessage` (through `self._out(q, scores)`, `gg=True`).
  - Ensure `gg=True` and `gg=False` produce bit-for-bit identical score arrays (parity invariant).
- **Proposer**:
  - Return a `Batch(attr, start, end, quotes)` from `propose(d)`.
  - Attach `self.door = Door(self.name)` and `self.card = VAPICard(..., units_in_range)`.
  - For parallel multi-proposer branching from a shared E0 state, fork via `fork.BranchStore.fork()`
    so partial branch failures roll back cleanly without corrupting the source E0.

### 5. Wire into `Hub` / `build_e0` and update contracts

- Attach the new spoke to `Hub(reg, spokes, gg=...)` or pass the proposer to `build_e0(...)`.
- If you added a new architectural component, add its **Owns / Calls / Must not do** entry to both
  `docs/ARCHITECTURE-CONTRACTS.md` and `code/dmp_layered/contracts.py:CONTRACTS`.

### 6. Verify and test

Run the full test suite and verify every invariant before committing:

```bash
cd /workspace/limit-dmp
PYTHONPATH=code .venv/bin/python -m pytest code/tests -v
```

Confirm:
- `test_contracts.py`: `verify_spoke_isolation`, `verify_gate_double_check`,
  `verify_judge_no_implicit_pass`, and `verify_vapi_card_refutes_on_violation` all pass.
- `test_probe.py`: read-only probes never mutate `GGMessage`, `Judge`, `E0Claims`, or wake spokes.
- `test_negotiation.py`: strict `.CLM` and `ServerInfo` negotiation pass for `limit.clm` and
  fail hard on unknown fields or missing capabilities.
- `test_fork.py`: snapshot forks isolate branches and roll back all-or-nothing on partial failure.
- `test_vetm.py`: GG-on vs GG-off parity and `attack_test` remain 100% green.

## Common pitfalls

- **Silent fallback**: Falling back to a default codec or ignoring unknown `.CLM` fields hides
  drift. Always fail hard via `CapabilityError` / `CLMError` / `GGViolation`.
- **Cache mutation during inspection**: Calling `Judge.check()` inside a read-only probe mutates
  `Judge._cache_doc` / `Judge._cache`. Always route read-only checks through `probe.probe_unit()`.
- **Cross-spoke coupling**: Reading `hub` state or another spoke's scores inside `Spoke.step()`
  breaks `verify_spoke_isolation()`.
- **Unpinned registry changes**: Editing a registry file without updating `e0.registry.sha256`
  in `.CLM` will (and should) fail `load_clm()`.
