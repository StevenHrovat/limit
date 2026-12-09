"""Print merged results and budget tables (markdown) from one or more results/*.json files."""
import json
import sys


def fmt(x, nd=3):
    return f"{x:.{nd}f}"


def human(x):
    for unit, div in (("G", 1e9), ("M", 1e6), ("k", 1e3)):
        if x >= div:
            return f"{x/div:.1f}{unit}"
    return f"{x:.0f}"


merged = {}
for path in sys.argv[1:]:
    r = json.load(open(path))
    if r["dataset"] not in merged:
        merged[r["dataset"]] = dict(r, methods=[])
    merged[r["dataset"]]["methods"].extend(r["methods"])
for res in merged.values():
    print(f"\n#### {res['dataset']} ({res['n_docs']} documents, {res['n_queries']} queries)\n")
    print("| Method | R@2 | R@10 | R@100 |")
    print("|---|---|---|---|")
    for m in res["methods"]:
        print(f"| {m['method']} | {fmt(m['recall@2'])} | {fmt(m['recall@10'])} | {fmt(m['recall@100'])} |")
    print("\n| Method | stored floats / doc | stored ints / doc | vectors / doc | mult-adds / query | wall s / query |")
    print("|---|---|---|---|---|---|")
    for m in res["methods"]:
        print(f"| {m['method']} | {m['floats_per_doc']:.0f} | {m['ints_per_doc']:.0f} | {m['vectors_per_doc']:.0f} | "
              f"{human(m['query_mult_adds'])} | {m['query_seconds_per_query']:.4f} |")
