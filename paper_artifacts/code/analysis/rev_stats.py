"""REV -- calibrated paired inference for the revised manuscript (stdlib only).


Binary paired outcomes (R0, J, J0): two-sided exact McNemar test on discordant tasks.
Task compliance T (bounded continuous): paired sign-flip permutation test (10,000 draws).
Repair (3 training seeds): per-task seed-averaged difference -> sign-flip test; two-level CI.
Multiplicity: Holm within each stated family (column `family`, `holm_p`).


Levels: task-bootstrap 95% CI (5,000 resamples, seed 20240617, as the scorer). Paired differences:
paired task bootstrap (5,000, seed 42). J0 = J restricted to strictly valid selected objects (R0 = 1).


Writes REV/levels_archived.csv, REV/levels_controlled.csv, REV/tests_archived.csv,
REV/tests_controlled.csv, REV/tests_repair.csv, REV/levels_repair.csv, REV/archived_vs_controlled.csv.
"""
from __future__ import annotations


import json
import math
import os
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import interim_analysis as ia  # noqa: E402
from fstats import holm, mean, signflip_p, task_boot_ci, two_level_ci  # noqa: E402


F = HERE.parent
OUT = F / "REV"
ARCH = OUT / "archived_rescored"
AMENDED = OUT / "rescored_amended"
AMENDED_GROUP = {ARCH.resolve(): "archived", (F / "B2/rescored").resolve(): "B2",
                 (F / "R1_xling/rescored").resolve(): "R1_xling"}
# Policy P1: the Romanian adversarial travel prompts list no prices, so the budget requirement is dropped from
# T and J there (primary). REV_BUDGET_POLICY=keep reproduces the evaluator's own T and J (sensitivity analysis).
BUDGET_POLICY = os.environ.get("REV_BUDGET_POLICY", "drop")
assert BUDGET_POLICY in ("drop", "keep")
DROPPED_CHECKS = {("adversarial", "ro"): {"check_budget_limit"}}
RES = OUT if BUDGET_POLICY == "drop" else OUT / "sensitivity_budget_kept"
RES.mkdir(parents=True, exist_ok=True)
NAMES = {  # key: (display, archive file stem or None)
    "p-llama31-it": ("Llama-3.1-8B-Instruct", "llama-3.1-8b-instruct"),
    "p-llama3-it": ("Meta-Llama-3-8B-Instruct", None),
    "p-gemma2-it": ("Gemma-2-9B-it", "gemma-2-9b-it"),
    "p-gemma7-it": ("Gemma-7B-it", "gemma-7b-it"),
    "rogemma-dpo": ("RoGemma-7B-DPO", "rogemma-7b-instruct-dpo"),
    "rogemma2-dpo": ("RoGemma2-9B-DPO", "rogemma2-9b-instruct-dpo"),
    "rogemma2-sft": ("RoGemma2-9B-SFT", None),
    "rollama2-sft": ("RoLlama2-7B-Inst", "rollama2-7b-instruct"),
    "rollama3-dpo": ("RoLlama3-8B-DPO", "rollama3-8b-instruct-dpo"),
    "rollama31-dpo": ("RoLlama3.1-8B-DPO", "rollama3.1-8b-instruct-dpo"),
    "romistral-dpo": ("RoMistral-7B-DPO", "romistral-7b-instruct-dpo"),
    "romistral-sft": ("RoMistral-7B-SFT", None),
}
PAIRS_ARCH = [("p-llama31-it", "rollama31-dpo"), ("p-gemma2-it", "rogemma2-dpo")]
PAIRS_CTRL = [("p-llama31-it", "rollama31-dpo"), ("p-llama3-it", "rollama3-dpo"),
              ("p-gemma2-it", "rogemma2-dpo"), ("p-gemma2-it", "rogemma2-sft")]
ADAPTED8 = ["rollama31-dpo", "rogemma2-dpo", "rogemma2-sft", "rollama3-dpo", "romistral-dpo", "romistral-sft",
            "rollama2-sft", "rogemma-dpo"]
B2TAG = {"p-llama31-it": "llama31-parent", "rollama31-dpo": "llama31-adapted",
         "p-gemma2-it": "gemma2-parent", "rogemma2-dpo": "gemma2-adapted"}
METRICS = [("T", "T"), ("R0", "raw_ok"), ("Rq", "normalized_ok"), ("Rr", "recovered"), ("S", "schema"),
           ("J", "joint"), ("J0", None), ("QA", "QA")]




def lang_of(d):
    last = pathlib.Path(d).name.rsplit("_", 1)[-1]
    return last if last in ("ro", "en", "de") else "ro"




def resolve_dir(d):
    """German runs are read from their amendment-A1 rescoring (rev_eval_amendment.py); all others as scored."""
    d = pathlib.Path(d)
    if lang_of(d) != "de":
        return d
    a = AMENDED / AMENDED_GROUP[d.parent.resolve()] / d.name
    if not (a / "summary.json").exists():
        raise FileNotFoundError(f"German run without amendment-A1 rescoring: {d} (run rev_amendment_check.py)")
    return a




def policy_T_J(r, split, lang):
    """T and J after removing requirements that the prompt gives no information to satisfy (policy P1)."""
    drop = DROPPED_CHECKS.get((split, lang), set()) if BUDGET_POLICY == "drop" else set()
    if not drop:
        return float(r["T"]), float(r["joint"])
    sat = [c["satisfied"] for c in r["constraints"] if c["check_fn"] not in drop]
    return sum(sat) / len(sat), float(bool(r["schema"]) and all(sat))




def load(d):
    """per-task dict of metric -> value for eligible tasks of one scored run."""
    d = pathlib.Path(d)
    if not (d / "summary.json").exists():
        return None
    d = resolve_dir(d)
    split, lang = json.load(open(d / "summary.json"))["split"], lang_of(d)
    out = {}
    for line in open(d / "per_instance.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if not r["eligible"]:
            continue
        t, j = policy_T_J(r, split, lang)
        v = {"T": t, "R0": float(r["raw_ok"]), "Rq": float(r["normalized_ok"]),
             "Rr": float(r["recovered"]), "S": float(r["schema"]), "J": j,
             "J0": float(bool(j) and bool(r["raw_ok"])), "family": r["family"]}
        if r.get("QA") is not None:
            v["QA"] = float(r["QA"])
        out[r["instance_id"]] = v
    return out




def arch_dir(key, split, lang):
    stem = NAMES[key][1]
    return None if stem is None else ARCH / f"{stem}_{split}_{lang}"




def ctrl_dir(key, split, lang):
    if lang == "ro":
        if key.startswith("p-"):
            return F / "B3/rescored" / f"base_{key}_{split}"
        return F / "B_repair/rescored" / f"base_{key}_{split}"
    if key in B2TAG:
        return F / "B2/rescored" / f"{B2TAG[key]}_native_{split}_{lang}"
    return F / "R1_xling/rescored" / f"{key}_native_{split}_{lang}"




def mcnemar_p(a, b):
    """Exact two-sided McNemar on paired binary lists a, b."""
    n01 = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)
    n10 = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)
    n = n01 + n10
    if n == 0:
        return 1.0, n01, n10
    k = min(n01, n10)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, p), n01, n10




def paired_boot(diffs):
    return task_boot_ci(diffs, seed=42)




def levels(dirfn, keys, cells):
    rows = []
    for k in keys:
        for split, lang in cells:
            d = dirfn(k, split, lang)
            x = load(d) if d else None
            if not x:
                continue
            ids = sorted(x)
            row = {"checkpoint": NAMES[k][0], "key": k, "split": split, "lang": lang, "n": len(ids)}
            for m, _ in METRICS:
                vals = [x[i][m] for i in ids if m in x[i]]
                if not vals:
                    continue
                row[m] = round(mean(vals), 4)
                if m in ("T", "J", "J0"):
                    lo, hi = task_boot_ci(vals, seed=20240617)
                    row[f"{m}_ci"] = f"[{lo:.4f}, {hi:.4f}]"
                if m == "QA":
                    row["QA_n"] = len(vals)
            rows.append(row)
    return rows




def contrast(a, b, metric):
    """b - a on shared tasks: estimate, paired CI, test."""
    ids = sorted(set(a) & set(b))
    xa, xb = [a[i][metric] for i in ids], [b[i][metric] for i in ids]
    diffs = [y - x for x, y in zip(xa, xb)]
    lo, hi = paired_boot(diffs)
    if metric == "T":
        p, test, extra = signflip_p(diffs), "sign-flip", ""
    else:
        p, n01, n10 = mcnemar_p(xa, xb)
        test, extra = "exact McNemar", f"{n01}/{n10}"
    return {"n": len(ids), "a": round(mean(xa), 4), "b": round(mean(xb), 4), "delta": round(mean(diffs), 4),
            "ci_lo": round(lo, 4), "ci_hi": round(hi, 4), "test": test, "discordant_0to1/1to0": extra, "p": p}




def did(pa, pb, metric="T"):
    """(adapted EN - RO) - (parent EN - RO) per task; pa/pb = dict lang -> per-task dict."""
    ids = sorted(set(pa["ro"]) & set(pa["en"]) & set(pb["ro"]) & set(pb["en"]))
    d = [(pb["en"][i][metric] - pb["ro"][i][metric]) - (pa["en"][i][metric] - pa["ro"][i][metric]) for i in ids]
    lo, hi = paired_boot(d)
    return {"n": len(ids), "delta": round(mean(d), 4), "ci_lo": round(lo, 4), "ci_hi": round(hi, 4),
            "test": "sign-flip", "p": signflip_p(d)}




def finish(rows):
    fams = {}
    for i, r in enumerate(rows):
        fams.setdefault(r["family"], {})[i] = r["p"]
    for fam, pv in fams.items():
        adj = holm(pv)
        for i, p in adj.items():
            rows[i]["holm_p"] = round(p, 5)
            rows[i]["family_size"] = len(pv)
    for r in rows:
        r["p"] = float(f"{r['p']:.3g}")
    return rows




def tests(dirfn, pairs, keys, tag, adv_langs=("ro",)):
    rows = []
    data = {}
    for k in keys:
        for split, langs in (("standard", ("ro", "en", "de")), ("adversarial", adv_langs)):
            for lang in langs:
                d = dirfn(k, split, lang)
                data[(k, split, lang)] = load(d) if d else None
    fam_pair = f"{tag}: parent-vs-adapted"
    for p, a in pairs:
        for split, langs in (("standard", ("ro", "en", "de")), ("adversarial", adv_langs)):
            for lang in langs:
                A, B = data.get((p, split, lang)), data.get((a, split, lang))
                if not A or not B:
                    continue
                for m in ("T", "R0", "J"):
                    rows.append({"family": fam_pair, "contrast": f"{NAMES[a][0]} - {NAMES[p][0]}", "split": split,
                                 "lang": lang, "metric": m, **contrast(A, B, m)})
    for k in keys:
        A, B = data.get((k, "standard", "ro")), data.get((k, "standard", "en"))
        if A and B:
            rows.append({"family": f"{tag}: EN-RO task compliance", "contrast": f"{NAMES[k][0]} EN - RO",
                         "split": "standard", "lang": "en-ro", "metric": "T", **contrast(A, B, "T")})
    for p, a in pairs:
        pa = {l: data.get((p, "standard", l)) for l in ("ro", "en")}
        pb = {l: data.get((a, "standard", l)) for l in ("ro", "en")}
        if all(pa.values()) and all(pb.values()):
            rows.append({"family": f"{tag}: difference-in-differences", "contrast": f"{NAMES[a][0]} vs {NAMES[p][0]}",
                         "split": "standard", "lang": "(en-ro)", "metric": "T", **did(pa, pb)})
    return finish(rows)




def repair():
    lev, rows = [], []
    R = F / "B_repair/rescored"
    for k in ADAPTED8:
        for split in ("standard", "adversarial"):
            b = load(R / f"base_{k}_{split}")
            seeds = [load(R / f"{k}_4kv2_s{s}_{split}") for s in range(3)]
            ids = sorted(b)
            lv = {"checkpoint": NAMES[k][0], "split": split, "n": len(ids)}
            for m, _ in METRICS:
                if m == "QA" and split == "adversarial":
                    continue
                bi = [i for i in ids if m in b[i]]
                lv[f"base_{m}"] = round(mean([b[i][m] for i in bi]), 4)
                sm = [mean([s[i][m] for i in bi]) for s in seeds]
                lv[f"rep_{m}"] = round(mean(sm), 4)
                lv[f"rep_{m}_seed_range"] = round(max(sm) - min(sm), 4)
            lev.append(lv)
            for m in ("T", "R0", "J", "J0"):
                dl = [[s[i][m] - b[i][m] for i in ids] for s in seeds]
                lo, hi = two_level_ci(dl)
                plo, phi = paired_boot([mean(c) for c in zip(*dl)])
                sm = [mean(x) for x in dl]
                rows.append({"family": "repair: T and J, both splits" if m in ("T", "J") else f"repair: {m} (secondary)",
                             "checkpoint": NAMES[k][0], "split": split, "metric": m, "n": len(ids),
                             "delta": round(mean(sm), 4), "per_seed": "|".join(f"{x:+.4f}" for x in sm),
                             "two_level_ci": f"[{lo:.4f}, {hi:.4f}]", "task_ci_seedavg": f"[{plo:.4f}, {phi:.4f}]",
                             "test": "sign-flip (seed-averaged)", "p": signflip_p([mean(c) for c in zip(*dl)])})
    ia.write(RES / "levels_repair.csv", lev)
    ia.write(RES / "tests_repair.csv", finish(rows))
    return lev, rows




def arch_vs_ctrl(la, lc):
    c = {(r["key"], r["split"], r["lang"]): r for r in lc}
    rows = []
    for r in la:
        x = c.get((r["key"], r["split"], r["lang"]))
        if x:
            rows.append({"checkpoint": r["checkpoint"], "split": r["split"], "lang": r["lang"],
                         **{f"{m}_archived": r.get(m) for m in ("T", "R0", "J")},
                         **{f"{m}_controlled": x.get(m) for m in ("T", "R0", "J")},
                         "dJ_controlled_minus_archived": round(x["J"] - r["J"], 4)})
    ia.write(RES / "archived_vs_controlled.csv", rows)
    return rows




if __name__ == "__main__":
    cells = [("standard", "ro"), ("standard", "en"), ("standard", "de"), ("adversarial", "ro")]
    arch_keys = [k for k, v in NAMES.items() if v[1]]
    la = levels(arch_dir, arch_keys, cells)
    ia.write(RES / "levels_archived.csv", la)
    lc = levels(ctrl_dir, list(NAMES), cells)
    ia.write(RES / "levels_controlled.csv", lc)
    ta = tests(arch_dir, PAIRS_ARCH, arch_keys, "archived")
    ia.write(RES / "tests_archived.csv", ta)
    tc = tests(ctrl_dir, PAIRS_CTRL, list(NAMES), "controlled")
    ia.write(RES / "tests_controlled.csv", tc)
    repair()
    for r in arch_vs_ctrl(la, lc):
        if r["lang"] == "ro":
            print(r)
    print(len(la), len(lc), len(ta), len(tc))



