"""Markdown tables for the vETM section of DMP_REPORT.md from results/vetm-*.json."""
import json
import sys

BASE = {"limit": {"BM25 (first report)": (0.928, 0.946, 0.965), "Clause vectors r=64 (first report)": (0.961, 0.967, 0.970),
                  "ColBERT-96 (first report)": (0.750, 0.901, 0.950),
                  "Chained DMP-ETM with single-vector door (first report)": (0.828, 0.840, 0.840),
                  "Chained, GG content channels (first report)": (0.708, 0.720, 0.720)},
        "limit-small": {"BM25 (first report)": (0.992, 1.000, 1.000), "Clause vectors r=64 (first report)": (0.983, 0.997, 1.000),
                        "ColBERT-96 (first report)": (0.987, 1.000, 1.000)}}
for path in sys.argv[1:]:
    r = json.load(open(path))
    d = r["dataset"]
    print(f"\n#### {d} ({r['n_docs']} documents, {r['n_queries']} queries)\n")
    print("| Arm | GG off R@2 / R@10 / R@100 | GG on R@2 / R@10 / R@100 |")
    print("|---|---|---|")
    for name, v in BASE[d].items():
        print(f"| {name} | {v[0]:.3f} / {v[1]:.3f} / {v[2]:.3f} | not applicable |")
    names = []
    for a in r["arms"]:
        if a["arm"] not in names:
            names.append(a["arm"])
    for n in names:
        row = {a["gg"]: a for a in r["arms"] if a["arm"] == n}
        f = lambda a: f"{a['recall@2']:.3f} / {a['recall@10']:.3f} / {a['recall@100']:.3f}"
        print(f"| {n} | {f(row[False])} | {f(row[True])} |")
    st = r["storage"]
    print("\n| Storage (numbers per document, registry share included) | value |\n|---|---|")
    for k in ("units_per_doc_A1", "registry_numbers_per_doc", "A1_numbers_ids_only", "A1_numbers_with_spans", "A2_numbers_raw",
              "A2_numbers_gg", "A3_numbers_raw", "A3_numbers_gg"):
        print(f"| {k} | {st[k]:.1f} |")
    print(f"| registry bytes | {st['registry_bytes']} |")
    for gg in ("off", "on"):
        b = r["integrity"]["build_gg_" + gg]
        print(f"\nBuild, GG {gg}: {b['build_seconds']:.1f} s; E0 units full / drop grammar / drop vii_proposer = {b['e0_units']['full']} / {b['e0_units']['noP1']} / {b['e0_units']['noP2']}; grammar OPEN regions {b['grammar_open_regions']}")
        print("\n| Proposer | proposed | PASS new | PASS duplicate | FAIL | OPEN |\n|---|---|---|---|---|---|")
        for p, s in b["per_proposer"].items():
            print(f"| {p} | {s['proposed']} | {s['pass_new']} | {s['pass_dup']} | {s['fail']} | {s['open']} |")
        if gg == "off":
            for p, s in b["per_proposer"].items():
                for k, v in s["reasons"].items():
                    print(f"* {p}: {k}: {v}")
