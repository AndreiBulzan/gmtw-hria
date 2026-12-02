"""Interim analysis of finished Part B jobs (re-runnable; reads whatever exists).


Writes:
  B2/B2_cells.csv            model x template x split x language: T, R0, J, n
  B2/B2_interaction.csv      weights x template contrasts per split x language
  B5/B5_vs_free.csv          constrained vs free (BOS-fixed base) T/R0/J per checkpoint/split
  B3/B3_gmtw_deltas.csv      parents: per-seed + pooled dJ/dT/dR0 with two-level CI
  B3/B3_academic.csv         parents: base vs repaired academic averages (raw; chat for s0)
  JSB/JSB_rates.csv          BOS-fixed JSONSchemaBench validity, 1,210 + 706, base & seeds
  SUMMARY/factorial_overview.csv  adapted vs parent: dJ, dSchema, dAcademic raw/chat
"""
from __future__ import annotations


import csv
import glob
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fstats import mean, signflip_p, task_boot_ci, two_level_ci  # noqa: E402


F = HERE.parent
REPO = HERE.parents[2]
STORE = pathlib.Path("/mnt/DE01/Groundtruth/bmorariu/followup_runs")
SUB = json.loads((F / "A2/A2_subset_ids.json").read_text())
T = {"_ro_arc_challenge": ("ARC", "acc_norm,none"), "_ro_mmlu": ("MMLU", "acc,none"),
     "_ro_winogrande": ("Winogrande", "acc,none"), "_ro_hellaswag": ("HellaSwag", "acc_norm,none"),
     "_ro_gsm8k": ("GSM8k", "exact_match,strict-match"), "_ro_truthfulqa": ("TruthfulQA", "acc,none")}
FULL = {"ARC": [0, 1, 3, 5, 10, 25], "MMLU": [0, 1, 3, 5], "Winogrande": [0, 1, 3, 5],
        "HellaSwag": [0, 1, 3, 5, 10], "GSM8k": [1, 3, 5], "TruthfulQA": [0]}
MATCHED = dict(FULL, Winogrande=[1, 3, 5])
LL5 = ["ARC", "MMLU", "Winogrande", "HellaSwag", "TruthfulQA"]
PARENTS = [("Llama-3.1-8B-Instruct", "p-llama31-it", "RoLlama3.1-8B-DPO", "rollama31-dpo"),
           ("Meta-Llama-3-8B-Instruct", "p-llama3-it", "RoLlama3-8B-DPO", "rollama3-dpo"),
           ("Mistral-7B-Instruct-v0.3*", "p-mistral-it", "RoMistral-7B-DPO", "romistral-dpo"),
           ("gemma-2-9b-it", "p-gemma2-it", "RoGemma2-9B-DPO", "rogemma2-dpo"),
           ("gemma-7b-it*", "p-gemma7-it", "RoGemma-7B-DPO", "rogemma-dpo"),
           ("Llama-2-7b-chat*", "p-llama2-chat", "RoLlama2-7B", "rollama2-sft")]
ADAPTED = ["rollama31-dpo", "rogemma2-dpo", "rogemma2-sft", "rollama3-dpo", "romistral-dpo",
           "romistral-sft", "rollama2-sft", "rogemma-dpo"]




def write(path, rows):
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)




def summ(d):
    s = json.load(open(d / "summary.json"))
    return {"T": s["T"]["mean"], "R0": s["raw_ok"]["mean"], "J": s["joint"]["mean"], "n": s["n"]}




def per_inst(d, key):
    out = {}
    for line in open(d / "per_instance.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["eligible"] and r.get(key) is not None:
            out[r["instance_id"]] = float(r[key])
    return out




def b2():
    R = F / "B2/rescored"
    if not R.exists():
        return
    cells = []
    for d in sorted(R.iterdir()):
        if not (d / "summary.json").exists():
            continue
        model, mode, split, lang = d.name.rsplit("_", 3)
        cells.append({"model": model, "template": mode, "split": split, "lang": lang, **summ(d)})
    write(F / "B2/B2_cells.csv", cells)
    rows = []
    for fam in ("llama31", "gemma2"):
        for split, langs in (("standard", "ro en de"), ("adversarial", "ro en")):
            for lang in langs.split():
                def J(w, m, k="joint"):
                    d = R / f"{fam}-{w}_{m}_{split}_{lang}"
                    return per_inst(d, k) if (d / "summary.json").exists() else None
                for metric, key in (("J", "joint"), ("T", "T"), ("R0", "raw_ok")):
                    a = {(w, m): J(w, m, key) for w in ("parent", "adapted") for m in ("native", "none")}
                    if any(v is None for v in a.values()):
                        continue
                    ids = sorted(set.intersection(*[set(v) for v in a.values()]))
                    pn, pnone, an, anone = (a[("parent", "native")], a[("parent", "none")],
                                            a[("adapted", "native")], a[("adapted", "none")])
                    w_eff = [an[i] - pn[i] for i in ids]
                    t_par = [pn[i] - pnone[i] for i in ids]
                    t_ad = [an[i] - anone[i] for i in ids]
                    inter = [x - y for x, y in zip(t_ad, t_par)]
                    lo, hi = task_boot_ci(inter)
                    rows.append({"family": fam, "split": split, "lang": lang, "metric": metric, "n": len(ids),
                                 "parent_native": round(mean([pn[i] for i in ids]), 4),
                                 "parent_none": round(mean([pnone[i] for i in ids]), 4),
                                 "adapted_native": round(mean([an[i] for i in ids]), 4),
                                 "adapted_none": round(mean([anone[i] for i in ids]), 4),
                                 "weights_effect_native": round(mean(w_eff), 4),
                                 "template_effect_parent": round(mean(t_par), 4),
                                 "template_effect_adapted": round(mean(t_ad), 4),
                                 "interaction": round(mean(inter), 4),
                                 "interaction_ci_lo": round(lo, 4), "interaction_ci_hi": round(hi, 4),
                                 "interaction_signflip_p": round(signflip_p(inter, n_perm=5000), 4)})
    write(F / "B2/B2_interaction.csv", rows)




def b5():
    R, N = F / "B5/rescored", F / "B_repair/rescored"
    rows = []
    for k in ADAPTED:
        for split in ("standard", "adversarial"):
            c, f = R / f"base_{k}_constrained_{split}", N / f"base_{k}_{split}"
            if not (c / "summary.json").exists():
                continue
            sc, sf = summ(c), summ(f)
            dJ = [a - b for a, b in zip(*[[per_inst(x, "joint")[i] for i in sorted(per_inst(f, "joint"))] for x in (c, f)])]
            lo, hi = task_boot_ci(dJ)
            rep = [summ(N / f"{k}_4kv2_s{s}_{split}") for s in (0, 1, 2)]
            rows.append({"checkpoint": k, "split": split, "free_T": round(sf["T"], 4), "constrained_T": round(sc["T"], 4),
                         "free_R0": round(sf["R0"], 4), "constrained_R0": round(sc["R0"], 4),
                         "free_J": round(sf["J"], 4), "constrained_J": round(sc["J"], 4),
                         "dJ_constrained_minus_free": round(sc["J"] - sf["J"], 4), "dJ_ci_lo": round(lo, 4), "dJ_ci_hi": round(hi, 4),
                         "repaired_J_mean3": round(mean([r["J"] for r in rep]), 4)})
    write(F / "B5/B5_vs_free.csv", rows)




def gmtw_deltas(R, prefix, base, seeds):
    out = []
    for split in ("standard", "adversarial"):
        bd = R / f"base_{base}_{split}"
        if not (bd / "summary.json").exists():
            continue
        sd = [R / f"{prefix}_s{s}_{split}" for s in seeds if (R / f"{prefix}_s{s}_{split}/summary.json").exists()]
        if not sd:
            continue
        for metric, key in (("T", "T"), ("R0", "raw_ok"), ("J", "joint")):
            b = per_inst(bd, key); ids = sorted(b)
            dl = [[per_inst(d, key)[i] - b[i] for i in ids] for d in sd]
            sm = [mean(d) for d in dl]
            lo, hi = two_level_ci(dl) if len(dl) > 1 else task_boot_ci(dl[0])
            out.append({"split": split, "metric": metric, "n_seeds": len(dl), "base": round(mean([b[i] for i in ids]), 4),
                        "delta_mean": round(mean(sm), 4), "seed_min": round(min(sm), 4), "seed_max": round(max(sm), 4),
                        "per_seed": "|".join(f"{x:+.4f}" for x in sm), "ci_lo": round(lo, 4), "ci_hi": round(hi, 4),
                        "signflip_p": round(signflip_p([mean(c) for c in zip(*dl)], n_perm=5000), 4)})
    return out




def acad(run_dirs, ladder):
    v = {}
    for f in run_dirs:
        k = int(f.split("/fs")[1].split("/")[0])
        for t, res in json.load(open(f))["results"].items():
            if t in T:
                v[(T[t][0], k)] = 100 * res[T[t][1]]
    o = {t: mean([v[(t, k)] for k in l]) for t, l in ladder.items() if all((t, k) in v for k in l)}
    if len(o) == 6:
        o["Academic"] = mean([o[t] for t in ladder])
        o["LL5"] = mean([o[t] for t in LL5])
    return o




def acad_run(set_, name, ladder):
    return acad(glob.glob(f"{STORE}/{set_}/{name}/fs*/*/results_*.json"), ladder)




def b3():
    R = F / "B3/rescored"
    gm, ac = [], []
    for disp, key, adisp, akey in PARENTS:
        for r in gmtw_deltas(R, f"{key}_4kv2", key, range(5)):
            gm.append({"parent": disp, **r})
        b = acad_run("B3", f"base_{key}_raw_lim", FULL)
        if "Academic" not in b:
            continue
        reps = {s: acad_run("B3", f"{key}_4kv2_s{s}_raw_lim", FULL) for s in range(5)}
        reps = {s: x for s, x in reps.items() if "Academic" in x}
        bc = acad_run("B3", f"base_{key}_chat_lim", MATCHED)
        rc = acad_run("B3", f"{key}_4kv2_s0_chat_lim", MATCHED)
        for t in ("Academic", "LL5", "MMLU", "GSM8k"):
            ds = [reps[s][t] - b[t] for s in sorted(reps)]
            ac.append({"parent": disp, "metric": t, "base_raw": round(b[t], 2), "n_seeds": len(ds),
                       "delta_raw_mean": round(mean(ds), 2) if ds else "", "delta_raw_per_seed": "|".join(f"{x:+.2f}" for x in ds),
                       "base_chat": round(bc[t], 2) if t in bc else "", "delta_chat_s0": round(rc[t] - bc[t], 2) if t in rc and t in bc else ""})
    write(F / "B3/B3_gmtw_deltas.csv", gm)
    write(F / "B3/B3_academic.csv", ac)




def jsb():
    rows = []
    for set_, keys in (("B_repair", ADAPTED), ("B3", [p[1] for p in PARENTS])):
        J = F / set_ / "jsb"
        for k in keys:
            arms = [("base", f"base_{k}")] + [(f"s{s}", f"{k}_4kv2_s{s}") for s in range(5)]
            for arm, nm in arms:
                p = J / f"{nm}_pass.jsonl"
                if not p.exists():
                    continue
                passed = {json.loads(l)["id"] for l in open(p, encoding="utf-8")}
                for sub in ("nontrivial_1210", "strict_706"):
                    v = [1.0 if i in passed else 0.0 for i in SUB[sub]]
                    lo, hi = task_boot_ci(v)
                    rows.append({"set": set_, "model": k, "arm": arm, "subset": sub, "n": len(v),
                                 "rate_pct": round(100 * mean(v), 2), "ci_lo": round(100 * lo, 2), "ci_hi": round(100 * hi, 2)})
    write(F / "JSB/JSB_rates.csv", rows)
    return rows




def overview(jrows):
    def jsb_delta(set_, k, sub):
        r = [x for x in jrows if x["set"] == set_ and x["model"] == k and x["subset"] == sub]
        b = [x["rate_pct"] for x in r if x["arm"] == "base"]
        s = [x["rate_pct"] for x in r if x["arm"] != "base"]
        return (round(mean(s) - b[0], 2), len(s)) if b and s else ("", 0)
    rows = []
    b1 = {r["checkpoint"]: r for r in csv.DictReader(open(F / "B1/B1_summary.csv"))}
    a3 = {(r["checkpoint"], r["task"]): r for r in csv.DictReader(open(F / "A3/A3_main8_deltas.csv"))}
    bre = {(r["checkpoint"], r["split"], r["metric"]): r for r in csv.DictReader(open(F / "B_repair/B_repair_seed_pooled.csv"))}
    b3g = list(csv.DictReader(open(F / "B3/B3_gmtw_deltas.csv"))) if (F / "B3/B3_gmtw_deltas.csv").exists() else []
    b3a = list(csv.DictReader(open(F / "B3/B3_academic.csv"))) if (F / "B3/B3_academic.csv").exists() else []
    disp = {"rollama31-dpo": "RoLlama3.1-8B-DPO", "rollama3-dpo": "RoLlama3-8B-DPO", "romistral-dpo": "RoMistral-7B-DPO",
            "rogemma2-dpo": "RoGemma2-9B-DPO", "rogemma-dpo": "RoGemma-7B-DPO", "rollama2-sft": "RoLlama2-7B"}
    for pdisp, pkey, adisp, akey in PARENTS:
        x = bre[(adisp, "standard", "J")]
        ds, ns = jsb_delta("B_repair", akey, "nontrivial_1210")
        rows.append({"lineage": adisp, "model": adisp, "role": "adapted", "n_seeds_gmtw": 3,
                     "dJ_std": x["delta_mean"], "dJ_std_ci": f"[{x['two_level_ci_lo']}, {x['two_level_ci_hi']}]",
                     "dSchema_1210_pts": ds, "dAcad_raw": a3[(adisp, "Academic")]["delta_mean"],
                     "dLL5_raw_s0": b1[adisp]["ll5_loss_raw"], "dLL5_chat_s0": b1[adisp]["ll5_loss_chat"]})
        g = [r for r in b3g if r["parent"] == pdisp and r["split"] == "standard" and r["metric"] == "J"]
        a = {r["metric"]: r for r in b3a if r["parent"] == pdisp}
        ds, ns = jsb_delta("B3", pkey, "nontrivial_1210")
        rows.append({"lineage": adisp, "model": pdisp, "role": "parent", "n_seeds_gmtw": g[0]["n_seeds"] if g else 0,
                     "dJ_std": g[0]["delta_mean"] if g else "", "dJ_std_ci": f"[{g[0]['ci_lo']}, {g[0]['ci_hi']}]" if g else "",
                     "dSchema_1210_pts": ds,
                     "dAcad_raw": a["Academic"]["delta_raw_mean"] if "Academic" in a else "",
                     "dLL5_raw_s0": a["LL5"]["delta_raw_per_seed"].split("|")[0] if "LL5" in a and a["LL5"]["delta_raw_per_seed"] else "",
                     "dLL5_chat_s0": a["LL5"]["delta_chat_s0"] if "LL5" in a else ""})
    write(F / "SUMMARY/factorial_overview.csv", rows)
    return rows




if __name__ == "__main__":
    b2(); b5(); b3()
    jr = jsb()
    for r in overview(jr):
        print(" | ".join(f"{k}={v}" for k, v in r.items()))



