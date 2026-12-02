"""REV -- small extra numbers quoted in the text: repaired-adapted vs parent on J (RO standard, paired
sign-flip on the seed-averaged per-task difference, Holm over the 4 pairs), harness environment anchor."""
from __future__ import annotations


import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import interim_analysis as ia  # noqa: E402
from fstats import holm, mean, signflip_p, task_boot_ci  # noqa: E402
from rev_academic import ladder, rung_values, RET, ST  # noqa: E402
from rev_stats import RES, load  # noqa: E402


F = HERE.parent
out, pv = [], {}
for a, p in (("rollama31-dpo", "p-llama31-it"), ("rollama3-dpo", "p-llama3-it"), ("rogemma2-dpo", "p-gemma2-it"),
             ("rogemma2-sft", "p-gemma2-it")):
    for split in ("standard", "adversarial"):
        P = load(F / "B3/rescored" / f"base_{p}_{split}")
        S = [load(F / "B_repair/rescored" / f"{a}_4kv2_s{s}_{split}") for s in range(3)]
        ids = sorted(P)
        for m in ("T", "J", "J0"):
            d = [mean([s[i][m] for s in S]) - P[i][m] for i in ids]
            lo, hi = task_boot_ci(d, seed=42)
            r = {"adapted_repaired": a, "parent": p, "split": split, "metric": m, "parent_val": round(mean([P[i][m] for i in ids]), 4),
                 "repaired_val": round(mean([mean([s[i][m] for s in S]) for i in ids]), 4), "delta": round(mean(d), 4),
                 "ci": f"[{lo:.4f}, {hi:.4f}]", "p": signflip_p(d)}
            out.append(r)
            if m == "J":
                pv[(a, split)] = r["p"]
adj = holm({f"{k[0]}|{k[1]}": v for k, v in pv.items()})
for r in out:
    k = f"{r['adapted_repaired']}|{r['split']}"
    if r["metric"] == "J":
        r["holm_p_J_family8"] = round(adj[k], 5)
ia.write(RES / "repaired_vs_parent.csv", out)
for r in out:
    if r["metric"] == "J":
        print(r)
anc = ladder(rung_values(ST / "B1/anchor_base_rollama31-dpo_raw_lim_newenv"))
orig = ladder(rung_values(RET / "base_rollama31-dpo_lim"))
res = {"anchor_new_env_academic": round(anc["Academic"], 2), "original_env_academic": round(orig["Academic"], 2),
       "diff": round(anc["Academic"] - orig["Academic"], 2),
       "per_task_diff": {t: round(anc[t] - orig[t], 2) for t in ia.FULL}}
(F / "REV/harness_env_anchor.json").write_text(json.dumps(res, indent=1))
print(res)



