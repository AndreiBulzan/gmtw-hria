"""REV -- English JSONSchemaBench validity, recomputed from per-run pass lists (Table 9, Table S9).


Inputs: <set>/jsb/<run>_pass.jsonl (one JSON object per passing schema; only "id" is read),
A2/A2_subset_ids.json (1,210 non-trivial and 706 strict subsets), B7/family_split.json.
  JSON-only instructions:        B_repair/jsb/base_<k>_pass.jsonl, B_repair/jsb/<k>_4kv2_s<s>_pass.jsonl
  explanation-first instructions: JSB/paperbase/base_<k>_paperbase_aligned_pass.jsonl,
                                  JSB/paperbase/<k>_4kv2_s<s>_paperbase_aligned_pass.jsonl
  held-out structural families:   B7/jsb/<k>_b7_s<s>_pass.jsonl
Writes REV/jsb_matched.csv and REV/jsb_heldout.csv and checks the deltas against JSB/JSB_matched_deltas.csv and
B7/B7_transfer.csv when those exist.
"""
from __future__ import annotations


import csv
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import interim_analysis as ia  # noqa: E402
from fstats import mean, signflip_p, two_level_ci  # noqa: E402


F = HERE.parent
SUB = ia.SUB
DISP = {"rollama31-dpo": "RoLlama3.1-8B-DPO", "rollama3-dpo": "RoLlama3-8B-DPO", "romistral-dpo": "RoMistral-7B-DPO",
        "romistral-sft": "RoMistral-7B-SFT", "rogemma2-dpo": "RoGemma2-9B-DPO", "rogemma2-sft": "RoGemma2-9B-SFT",
        "rollama2-sft": "RoLlama2-7B", "rogemma-dpo": "RoGemma-7B-DPO"}




def passed(p):
    return {json.loads(l)["id"] for l in open(p, encoding="utf-8")}




def matched():
    fmts = {"JSON-only": lambda k, s: F / "B_repair/jsb" / (f"base_{k}_pass.jsonl" if s is None else f"{k}_4kv2_s{s}_pass.jsonl"),
            "explanation-first": lambda k, s: F / "JSB/paperbase" / (f"base_{k}_paperbase_aligned_pass.jsonl" if s is None
                                                                     else f"{k}_4kv2_s{s}_paperbase_aligned_pass.jsonl")}
    rows = []
    for fmt, path in fmts.items():
        for k, d in DISP.items():
            b = passed(path(k, None))
            seeds = [passed(path(k, s)) for s in range(3)]
            for sub in ("nontrivial_1210", "strict_706"):
                ids = SUB[sub]
                bv = [float(i in b) for i in ids]
                dl = [[float(i in s) - x for i, x in zip(ids, bv)] for s in seeds]
                lo, hi = two_level_ci(dl)
                rows.append({"prompt_format": fmt, "checkpoint": d, "subset": sub, "n": len(ids),
                             "base_pct": round(100 * mean(bv), 2),
                             "repaired_pct_mean": round(100 * mean([mean([float(i in s) for i in ids]) for s in seeds]), 2),
                             "repaired_per_seed": "|".join(f"{100 * mean([float(i in s) for i in ids]):.2f}" for s in seeds),
                             "delta_pts": round(100 * mean([mean(x) for x in dl]), 2),
                             "delta_ci": f"[{100 * lo:.2f}, {100 * hi:.2f}]",
                             "signflip_p": signflip_p([mean(c) for c in zip(*dl)])})
    ia.write(F / "REV/jsb_matched.csv", rows)
    return rows




def heldout():
    split = json.loads((F / "B7/family_split.json").read_text())
    rows = []
    for k, d in DISP.items():
        arms = [("base", F / "B_repair/jsb" / f"base_{k}_pass.jsonl")]
        arms += [(f"standard_s{s}", F / "B_repair/jsb" / f"{k}_4kv2_s{s}_pass.jsonl") for s in range(3)]
        arms += [(f"heldout_s{s}", F / "B7/jsb" / f"{k}_b7_s{s}_pass.jsonl") for s in range(3)]
        for arm, p in arms:
            s = passed(p)
            row = {"checkpoint": d, "arm": arm}
            for sub in ("nontrivial_1210", "strict_706"):
                for part in ("heldout", "seen"):
                    ids = split[f"{sub}_{part}_ids"]
                    row[f"{sub}_{part}_pct"] = round(100 * mean([float(i in s) for i in ids]), 2)
            rows.append(row)
    ia.write(F / "REV/jsb_heldout.csv", rows)
    return rows




def check(rows, ref, keyf_new, keyf_ref, col_new, col_ref):
    if not ref.exists():
        return "reference absent"
    r = {keyf_ref(x): float(x[col_ref]) for x in csv.DictReader(open(ref, encoding="utf-8"))}
    diffs = [abs(float(x[col_new]) - r[keyf_new(x)]) for x in rows if keyf_new(x) in r]
    return f"{len(diffs)} values compared, max |diff| = {max(diffs):.3f}"




if __name__ == "__main__":
    m = matched()
    print("matched deltas vs JSB/JSB_matched_deltas.csv:",
          check(m, F / "JSB/JSB_matched_deltas.csv", lambda x: (x["prompt_format"][:4], x["checkpoint"], x["subset"]),
                lambda x: (x["prompt_format"][:4], x["checkpoint"], x["subset"]), "delta_pts", "delta_pts"))
    h = heldout()
    inv = {v: k for k, v in DISP.items()}
    armmap = lambda a: a.replace("standard_", "4kv2_").replace("heldout_", "b7_")
    print("held-out validity vs B7/B7_transfer.csv:",
          check(h, F / "B7/B7_transfer.csv", lambda x: (inv[x["checkpoint"]], armmap(x["arm"])),
                lambda x: (x["checkpoint"], x["arm"]), "nontrivial_1210_heldout_pct", "nontrivial_1210_heldout_pct"))



