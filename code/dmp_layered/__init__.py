"""DMP-layered retrieval for the LIMIT benchmark (experimental, StevenHrovat/limit fork).

Read DMP_REPORT.md at the repository root first. Every DMP term used here is either
quoted from Steven Hrovat's repositories (with file and line in the report) or marked
there as an interpretation made for this experiment.

Modules:
  data        loaders for the repository's own MTEB-style jsonl files (data/limit, data/limit-small)
  metrics     recall@k via pytrec_eval (the library MTEB's retrieval evaluator uses)
  text        tokenisation and clause (item) splitting shared by every method
  im          per-layer embedding engines ("IM"): PhaseIM (unit-circle phase code) and DenseItemIM
  transcoder  the MW transcoder: carries a query and its candidate ledger from one layer to the next
  vbox        vBox results: claim X, theory T, named open step H, collapse
  etm         the ETM: the top-level running system (step, factor in [0,1], mass, ledger law)
  baselines   BM25, single-vector dense, ColBERT-style MaxSim
  e0          (vETM) label registry and the controlled-English grammar E0-LIMIT-1; see docs/vETM-E0-CLM-design.md
  judge       (vETM) the PASS / FAIL / OPEN judge for claim units, adapted from raredx-check
  vetm        (vETM) .CLM loader, proposers, E0.claims, spokes, hub; limit.clm is the example
  fork        (vETM) all-or-nothing snapshot forks for branching an E0 state into N isolated proposer branches
  probe       (vETM) read-only probe paths for GG messages, Judge, E0Claims, and Hub (no wake / no mutation)
  contracts   (vETM) machine-checkable 'Owns / Calls / Must not do' component contracts and verifiers
  negotiation (vETM) strict version/capability negotiation and unknown-field rejection at the GG / vII / CLM boundary
"""
