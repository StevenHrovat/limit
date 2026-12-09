"""Run 4 Part A bars from the Rust bench JSON files (v1 = first port; v2, v3 = two speed passes made after seeing v1)."""
import json, sys
out = {}
for tag in ("v1", "v2", "v3"):
    f = "results/run4-rust-codec.json" if tag == "v1" else "results/run4-rust-codec-%s.json" % tag
    r = json.load(open(f)); rows = {x["codec"]: x for x in r["rows"]}
    p, q = rows["xor-lead prev"], rows["plain-32"]
    tp, tq = p["encode_s"] + p["decode_s"], q["encode_s"] + q["decode_s"]
    B = 125e6
    be = (q["bytes_total"] - p["bytes_total"]) / (tp - tq) if tp > tq else float("inf")
    out[tag] = {"A1_zero_violations_and_identical_to_python": r["roundtrip_violations"] == 0 and r["rust_codes_identical_to_python"] == r["messages"],
                "A2_bytes_per_unit": p["bytes_per_unit"], "A2_pass": abs(p["bytes_per_unit"] - 14.89) <= 0.01,
                "A3_ratio_to_plain32": p["roundtrip_units_per_s"] / q["roundtrip_units_per_s"],
                "A3_pass": p["roundtrip_units_per_s"] >= 0.5 * q["roundtrip_units_per_s"],
                "A4_packed_s_at_1Gbit": tp + p["bytes_total"] / B, "A4_plain32_s_at_1Gbit": tq + q["bytes_total"] / B,
                "A4_pass": tp + p["bytes_total"] / B < tq + q["bytes_total"] / B, "A4_break_even_MB_per_s": be / 1e6,
                "A5_file_packed_s": p["file_roundtrip_s"], "A5_file_plain32_s": q["file_roundtrip_s"],
                "A5_pass": p["file_roundtrip_s"] < q["file_roundtrip_s"],
                "packed_units_per_s": p["roundtrip_units_per_s"], "plain32_units_per_s": q["roundtrip_units_per_s"]}
json.dump(out, open("results/run4-codec-bars.json", "w"), indent=1); print(json.dumps(out, indent=1))
