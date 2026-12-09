"""Run 4: export the full LIMIT grammar units (int64 LE columns + message offsets) and the Python codec's bytes, for the Rust port."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from dmp_layered.data import load_limit, REPO_ROOT
from dmp_layered.e0 import build_registry
from dmp_layered.judge import qhash_of
from dmp_layered.vetm import GrammarProposer
from dmp_layered.vii import UNIT_FIELDS, XorLeadCodec
out = os.path.join(REPO_ROOT, "cache", "run4", "units")
if os.path.exists(os.path.join(out, "done")):
    print("exists"); sys.exit()
os.makedirs(out, exist_ok=True)
corpus, _, _ = load_limit("limit"); ids = list(corpus); texts = [corpus[d] for d in ids]; ps = [t.encode() for t in texts]
reg = build_registry(ids, texts); gp = GrammarProposer(reg, ps); c = XorLeadCodec("grammar", UNIT_FIELDS, "prev")
cols = {f: [] for f in UNIT_FIELDS}; offs = [0]; codes = []; coffs = [0]
for d in range(1, reg.n_docs + 1):
    b = gp.propose(d)
    m = {"doc": np.full(len(b.attr), d, np.int64), "attr": np.array(b.attr, np.int64), "start": np.array(b.start, np.int64),
         "end": np.array(b.end, np.int64), "qhash": np.array([qhash_of(q.encode()) for q in b.quotes], np.int64)}
    for f in UNIT_FIELDS:
        cols[f].append(m[f])
    offs.append(offs[-1] + len(b.attr))
    x = c.encode(m); codes.append(x); coffs.append(coffs[-1] + len(x))
for f in UNIT_FIELDS:
    np.concatenate(cols[f]).astype("<i8").tofile(os.path.join(out, f + ".i64"))
np.array(offs, "<u8").tofile(os.path.join(out, "offsets.u64"))
open(os.path.join(out, "python_codes.bin"), "wb").write(b"".join(codes))
np.array(coffs, "<u8").tofile(os.path.join(out, "python_code_offsets.u64"))
open(os.path.join(out, "done"), "w").write("%d units, %d messages\n" % (offs[-1], len(offs) - 1))
print(offs[-1], len(offs) - 1, coffs[-1])
