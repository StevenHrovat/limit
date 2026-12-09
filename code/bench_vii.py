"""Run 3 codec benchmark (pre-registration section 1 + amendment 1): XOR + leading-zero codec vs plain int64 vs JSON,
on the grammar proposer's claim units of full LIMIT (one message per document, and bulk chunks). Median of 5 repetitions."""
import argparse, json, os, platform, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from dmp_layered.data import load_limit
from dmp_layered.e0 import build_registry
from dmp_layered.judge import qhash_of
from dmp_layered.vetm import GrammarProposer
from dmp_layered.vii import UNIT_FIELDS, JsonCodec, PlainCodec, XorLeadCodec, ultimate

ap = argparse.ArgumentParser(); ap.add_argument("--dataset", default="limit"); ap.add_argument("--out", required=True)
ap.add_argument("--reps", type=int, default=5); a = ap.parse_args()
corpus, _, _ = load_limit(a.dataset)
ids = list(corpus); texts = [corpus[d] for d in ids]; passages = [t.encode() for t in texts]
reg = build_registry(ids, texts)
gp = GrammarProposer(reg, passages)
msgs = []
for d in range(1, reg.n_docs + 1):
    b = gp.propose(d)
    msgs.append({"doc": np.full(len(b.attr), d, np.int64), "attr": np.array(b.attr, np.int64), "start": np.array(b.start, np.int64),
                 "end": np.array(b.end, np.int64), "qhash": np.array([qhash_of(q.encode()) for q in b.quotes], np.int64)})
n_units = sum(len(m["doc"]) for m in msgs)
allc = {f: np.concatenate([m[f] for m in msgs]) for f in UNIT_FIELDS}
CH = 65536
bulk = [{f: allc[f][s:s + CH] for f in UNIT_FIELDS} for s in range(0, n_units, CH)]
codecs = {"xor-lead prev": XorLeadCodec("grammar", UNIT_FIELDS, "prev"), "xor-lead key": XorLeadCodec("grammar", UNIT_FIELDS, "key"),
          "plain int64": PlainCodec(UNIT_FIELDS), "json": JsonCodec(UNIT_FIELDS)}
res = {"dataset": a.dataset, "units": n_units, "messages": len(msgs), "reps": a.reps, "python": platform.python_version(),
       "numpy": np.__version__, "cpu_count": os.cpu_count(), "note": "box shared with other jobs; wall-clock medians", "rows": []}
for gran, batches in (("per message (one document)", msgs), ("bulk (65,536 units)", bulk)):
    for name, c in codecs.items():
        enc_t, dec_t = [], []
        for r in range(a.reps):
            t = time.perf_counter(); codes = [c.encode(m) for m in batches]; enc_t.append(time.perf_counter() - t)
            t = time.perf_counter(); back = [c.decode(x) for x in codes]; dec_t.append(time.perf_counter() - t)
        smelly = sum(int(not all(np.array_equal(m[f], y[f]) for f in UNIT_FIELDS)) for m, y in zip(batches, back))
        ult = all(ultimate(x, c) for x in codes) if isinstance(c, XorLeadCodec) else None
        e, d = statistics.median(enc_t), statistics.median(dec_t)
        row = {"granularity": gran, "codec": name, "bytes_total": sum(len(x) for x in codes),
               "bytes_per_unit": sum(len(x) for x in codes) / n_units, "encode_s": e, "decode_s": d,
               "encode_units_per_s": n_units / e, "decode_units_per_s": n_units / d, "roundtrip_units_per_s": n_units / (e + d),
               "smelly_batches": smelly, "all_words_leading_one": ult}
        res["rows"].append(row); print(json.dumps(row), flush=True)
plain = {r["granularity"]: r["roundtrip_units_per_s"] for r in res["rows"] if r["codec"] == "plain int64"}
res["criterion_faster_than_plain"] = {r["granularity"]: r["roundtrip_units_per_s"] >= plain[r["granularity"]]
                                      for r in res["rows"] if r["codec"] == "xor-lead prev"}
json.dump(res, open(a.out, "w"), indent=1)
print(json.dumps(res["criterion_faster_than_plain"]))
