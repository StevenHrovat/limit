"""vBox results.

Definition quoted (StevenHrovat/gravity, docs/guid-v9/guid-v9-vbox.tex, lines 93-97): "For a theory T and
sentences H, X, the vBox VBox(T, H, X) is the statement T ∪ {H} ⊢ X. We call H the box's named open step."
docs/vbox/README.md: "The box never certifies H; it keeps H on the label." Collapse (README table): an
inconsistent T ∪ {H} makes the box hold every sentence, i.e. the box is vacuous.

Retrieval reading (OUR interpretation): a returned document is a vBox with
  X = "document d answers query q",
  T = the stored evidence of d (its clauses and their vIIs),
  H = the named open step still needed for X, or None when T alone gives X.
T alone gives X here when one clause of d contains every content token of q (a lexical identity check).
Otherwise H names the unverified semantic step with its measured factor. A box whose mass is 0 is
treated as collapsed (vacuous: it would "prove" anything) and is not returned.
"""
from dataclasses import dataclass
from typing import Optional


@dataclass
class VBox:
    doc_id: str
    claim: str                 # X
    evidence: str              # T, a short pointer to the clause(s) used
    open_step: Optional[str]   # H; None means closed (certified from T alone)
    mass: float                # ledger mass that reached the last layer

    @property
    def closed(self) -> bool:
        return self.open_step is None

    @property
    def collapsed(self) -> bool:
        return self.mass <= 0.0

    def sort_key(self):
        # closed boxes first, then by carried mass; ties keep corpus order (stable sort)
        return (0 if self.closed else 1, -self.mass)
