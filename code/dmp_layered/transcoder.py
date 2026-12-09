"""The MW transcoder: the door between two layers.

Sources (see DMP_REPORT.md): StevenHrovat/dmp 05-milky-way.md lines 1-4, "Milky Way is the one door into CMOS,
out of it and between its parts ... It speaks IM ... checks every message"; the encoder of
StevenHrovat/gravity docs/unified/ENCODER.md section 2 (reflection coefficient c = <psi, psi'>/||psi||^2,
factor in [0, 1], cost -log(factor)); the ledger law of docs/unified/ETM.md section 2,
mass(step x) <= e^delta * fac(x) * mass(x).
"MW transcoder" itself is not defined in any of Steven's repositories we searched. OUR interpretation:
the transcoder carries a query and its candidates' ledger masses from layer l to layer l+1. It
  1. re-encodes the query in layer l+1's own code (each layer has its own IM),
  2. computes each candidate's encoder factor at the new boundary, fac = clip(c, 0, 1)^2
     (the share of the query state that the document mirrors; 1 - fac is the Szego remainder 1 - |c|^2),
  3. passes mass' = fac * mass (floor delta = 0), and
  4. checks every message: unit norms (the identity is kept), factors in [0, 1], and the ledger law.
     A violated check raises instead of passing a wrong message on.
"""
import numpy as np


class LedgerViolation(RuntimeError):
    pass


def encoder_factor(c: np.ndarray) -> np.ndarray:
    return np.clip(c, 0.0, 1.0) ** 2


def check_unit(x: np.ndarray, what: str, tol: float = 1e-3):
    n = np.linalg.norm(x, axis=-1)
    bad = np.abs(n - 1.0) > tol
    if np.any(bad & (n > 0)):
        raise LedgerViolation(f"{what}: norm not kept (identity lost), max dev {np.abs(n - 1).max():.2e}")


class MWTranscoder:
    def __init__(self, item_im, delta: float = 0.0, gg: bool = False):
        self.im = item_im
        self.delta = delta
        self.gg = gg
        if gg:  # vIIs read as complex codes, leading phase removed (the GG content)
            from .gg import as_complex, gg_content
            self.items_c = gg_content(as_complex(item_im.item_vecs))

    def carry(self, q_vec: np.ndarray, cand: np.ndarray, mass: np.ndarray):
        """q_vec: query in the next layer's code (unit norm); cand: doc indices; mass: their masses.

        Returns (new_mass, fac, best_item_index_per_candidate)."""
        check_unit(np.abs(q_vec)[None, :] if self.gg else q_vec[None, :], "query at layer boundary")
        im = self.im
        if len(cand) == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0, np.int64)
        starts = im.offsets[cand]
        lens = im.offsets[cand + 1] - starts
        seg = np.concatenate([[0], np.cumsum(lens)[:-1]])
        total = int(lens.sum())
        pos = np.repeat(starts - seg, lens) + np.arange(total)      # positions in the flat clause list
        if self.gg:  # q_vec is the complex GG content; composition = complex multiplication, modulus
            sims = np.abs(self.items_c[im.flat_idx[pos]] @ np.conj(q_vec)).astype(np.float64)
        else:
            sims = im.item_vecs[im.flat_idx[pos]] @ q_vec
        c = np.maximum.reduceat(sims, seg)
        # position of the best clause inside each candidate (for the vBox evidence pointer)
        local = np.arange(total) - np.repeat(seg, lens)
        hit = np.where(sims == np.repeat(c, lens), local, np.iinfo(np.int64).max)
        best = np.minimum.reduceat(hit, seg)
        fac = encoder_factor(c)
        new_mass = fac * mass
        if np.any((fac < 0) | (fac > 1)):
            raise LedgerViolation("factor outside [0, 1]")
        if np.any(new_mass > np.exp(self.delta) * fac * mass + 1e-12):
            raise LedgerViolation("ledger law violated")
        return new_mass, fac, best
