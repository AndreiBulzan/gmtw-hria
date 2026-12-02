"""REV -- RoPE-corrected academic retention, per task / per shot, GSM8k flexible-extract, parents, IFEval.


Sources (see RoPEfix/README.md):
  base adapted, raw ladder   repair_study/retention/results/base_<k>_lim      (base configs: unaffected)
  repaired, raw ladder       affected (Llama-3/3.1, Mistral):  followup_runs/RoPEfix/B_repair/<k>_4kv2_s<s>_raw_lim
                                 (retrained adapters, base config.json restored)
                             unaffected (Gemma, Llama-2):      repair_study/retention/results/<k>_4kv2_s<s>_lim
                                 (original adapters; RoPE default, config loss is a no-op)
  retrained s0, unaffected   followup_runs/B1/<k>_4kv2_s0_retrain_raw_lim     (retrain-vs-original check)
  chat ladder                base: followup_runs/B1/base_<k>_chat_lim; repaired s0: RoPEfix (affected) or
                             B1 retrain (unaffected). Winogrande rungs 1/3/5 (0-shot crashes with a template).
  parents, raw ladder        followup_runs/B3/base_<p>_raw_lim
  IFEval                     followup_runs/B8 (base, unaffected repaired), followup_runs/RoPEfix/B8 (affected)


Writes REV/academic_main8.csv, REV/academic_per_task.csv, REV/academic_per_rung.csv, REV/academic_chat.csv,
REV/gsm8k_flex.csv, REV/parents_vs_adapted.csv, REV/ifeval.csv.
"""
from __future__ import annotations


import glob
import json
import os
import pathlib
import re
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import interim_analysis as ia  # noqa: E402
from fstats import holm, mean, signflip_p, two_level_ci  # noqa: E402


F = HERE.parent
REPO = HERE.parents[2]
RET = REPO / "repair_study/retention/results"
# Harness output root; set FOLLOWUP_RUNS=results/followup/harness_runs after unpacking the public archive.
ST = pathlib.Path(os.environ.get("FOLLOWUP_RUNS", "/mnt/DE01/Groundtruth/bmorariu/followup_runs"))
OUT = F / "REV"
LAD = ia.FULL
CHAT_LAD = ia.MATCHED
TASKS = list(LAD)
AFFECTED = {"rollama31-dpo", "rollama3-dpo", "romistral-dpo", "romistral-sft"}
DISP = {"rollama31-dpo": "RoLlama3.1-8B-DPO", "rogemma2-dpo": "RoGemma2-9B-DPO", "rogemma2-sft": "RoGemma2-9B-SFT",
        "rollama3-dpo": "RoLlama3-8B-DPO", "romistral-dpo": "RoMistral-7B-DPO", "romistral-sft": "RoMistral-7B-SFT",
        "rollama2-sft": "RoLlama2-7B-Inst", "rogemma-dpo": "RoGemma-7B-DPO"}
PARENT = {"rollama31-dpo": ("p-llama31-it", "Llama-3.1-8B-Instruct"), "rogemma2-dpo": ("p-gemma2-it", "Gemma-2-9B-it"),
          "rogemma2-sft": ("p-gemma2-it", "Gemma-2-9B-it"), "rollama3-dpo": ("p-llama3-it", "Meta-Llama-3-8B-Instruct")}




def rung_values(run_dir):
    v = {}
    for f in glob.glob(f"{run_dir}/fs*/*/results_*.json"):
        k = int(f.split("/fs")[-1].split("/")[0])
        for t, res in json.load(open(f))["results"].items():
            if t in ia.T:
                v[(ia.T[t][0], k)] = 100 * res[ia.T[t][1]]
    return v




def ladder(v, lad=LAD):
    o = {t: mean([v[(t, k)] for k in ks]) for t, ks in lad.items() if all((t, k) in v for k in ks)}
    if len(o) == len(lad):
        o["Academic"] = mean([o[t] for t in lad])
    return o




def repaired_dir(k, s):
    if k in AFFECTED:
        return ST / "RoPEfix/B_repair" / f"{k}_4kv2_s{s}_raw_lim"
    return RET / f"{k}_4kv2_s{s}_lim"




def main8():
    rows, task_rows, rung_rows = [], [], []
    for k, d in DISP.items():
        bv = rung_values(RET / f"base_{k}_lim")
        b = ladder(bv)
        reps = []
        for s in range(3):
            rv = rung_values(repaired_dir(k, s))
            reps.append(ladder(rv))
            for (t, sh), x in sorted(rv.items()):
                rung_rows.append({"checkpoint": d, "seed": s, "task": t, "shots": sh, "base": round(bv[(t, sh)], 2),
                                  "repaired": round(x, 2), "delta": round(x - bv[(t, sh)], 2)})
        assert all("Academic" in r for r in reps), k
        ds = [r["Academic"] - b["Academic"] for r in reps]
        row = {"checkpoint": d, "rope_affected": k in AFFECTED,
               "adapters": "retrained (base config restored)" if k in AFFECTED else "original",
               "acad_base": round(b["Academic"], 2), "acad_repaired_mean": round(mean([r["Academic"] for r in reps]), 2),
               "delta_mean": round(mean(ds), 2), "delta_per_seed": "|".join(f"{x:+.2f}" for x in ds),
               "seed_range": round(max(r["Academic"] for r in reps) - min(r["Academic"] for r in reps), 2)}
        if k not in AFFECTED:
            rt = ladder(rung_values(ST / "B1" / f"{k}_4kv2_s0_retrain_raw_lim"))
            row["retrained_s0_minus_original_s0"] = round(rt["Academic"] - reps[0]["Academic"], 2) if "Academic" in rt else ""
        rows.append(row)
        for t in TASKS:
            dt = [r[t] - b[t] for r in reps]
            task_rows.append({"checkpoint": d, "task": t, "base": round(b[t], 2),
                              "repaired_mean": round(mean([r[t] for r in reps]), 2), "delta_mean": round(mean(dt), 2),
                              "delta_per_seed": "|".join(f"{x:+.2f}" for x in dt)})
    ia.write(OUT / "academic_main8.csv", rows)
    ia.write(OUT / "academic_per_task.csv", task_rows)
    ia.write(OUT / "academic_per_rung.csv", rung_rows)
    return rows, task_rows




def chat():
    rows = []
    for k, d in DISP.items():
        b = ladder(rung_values(ST / "B1" / f"base_{k}_chat_lim"), CHAT_LAD)
        rd = ST / "RoPEfix/B_repair" / f"{k}_4kv2_s0_chat_lim" if k in AFFECTED else ST / "B1" / f"{k}_4kv2_s0_retrain_chat_lim"
        r = ladder(rung_values(rd), CHAT_LAD)
        row = {"checkpoint": d, "acad_base_chat": round(b["Academic"], 2), "acad_rep_s0_chat": round(r["Academic"], 2),
               "delta_chat_s0": round(r["Academic"] - b["Academic"], 2)}
        for t in TASKS:
            row[f"d_{t}"] = round(r[t] - b[t], 2)
        rows.append(row)
    ia.write(OUT / "academic_chat.csv", rows)
    return rows




# lm-eval's standard gsm8k "flexible-extract": last number-like span in the completion.
FLEX = re.compile(r"(-?[$0-9.,]{2,})|(-?[0-9]+)")
STRICT = re.compile(r"#### (\-?[0-9\.\,]+)")
IGN = [re.compile(p) for p in (",", r"\$", r"(?s).*#### ", r"\.$")]




def norm(s):
    s = s.strip().lower()
    for p in IGN:
        s = p.sub("", s)
    return s.strip()




def gsm_scores(run_dir):
    out = {}
    for f in glob.glob(f"{run_dir}/fs*/*/samples__ro_gsm8k_*.json*"):
        sh = int(f.split("/fs")[-1].split("/")[0])
        st = fl = hy = n = 0
        stored = 0.0
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            resp, tgt = r["resps"][0][0], norm(r["target"])
            m = STRICT.findall(resp)
            st += norm(m[0]) == tgt if m else 0
            mf = FLEX.findall(resp)
            fpred = norm([x for x in mf[-1] if x][0]) if mf else None
            fl += fpred == tgt
            hy += (norm(m[0]) == tgt) if m else (fpred == tgt)
            stored += float(r["exact_match"])
            n += 1
        out[sh] = (100 * st / n, 100 * fl / n, 100 * stored / n, n, 100 * hy / n)
    return out




def gsm_flex():
    rows = []
    pairs = []
    for k, d in DISP.items():
        rd = ST / "RoPEfix/B_repair" / f"{k}_4kv2_s0_chat_lim" if k in AFFECTED else ST / "B1" / f"{k}_4kv2_s0_retrain_chat_lim"
        pairs.append((d, "chat", "s0", ST / "B1" / f"base_{k}_chat_lim", rd))
    for s in range(3):
        pairs.append(("RoLlama3.1-8B-DPO", "raw", f"s{s}", ST / "B1/anchor_base_rollama31-dpo_raw_lim_newenv",
                      ST / "RoPEfix/B_repair" / f"rollama31-dpo_4kv2_s{s}_raw_lim"))
    for d, mode, seed, bd, rd in pairs:
        b, r = gsm_scores(bd), gsm_scores(rd)
        for sh in sorted(set(b) & set(r)):
            assert abs(b[sh][0] - b[sh][2]) < 1e-6 and abs(r[sh][0] - r[sh][2]) < 1e-6, (d, sh)  # strict re-derivation
            rows.append({"checkpoint": d, "template": mode, "seed": seed, "shots": sh, "n": b[sh][3],
                         "base_strict": round(b[sh][0], 2), "rep_strict": round(r[sh][0], 2),
                         "d_strict": round(r[sh][0] - b[sh][0], 2),
                         "base_flex": round(b[sh][1], 2), "rep_flex": round(r[sh][1], 2),
                         "d_flex": round(r[sh][1] - b[sh][1], 2),
                         "base_hybrid": round(b[sh][4], 2), "rep_hybrid": round(r[sh][4], 2),
                         "d_hybrid": round(r[sh][4] - b[sh][4], 2)})
    ia.write(OUT / "gsm8k_flex.csv", rows)
    return rows




def parents(main_rows):
    rows = []
    m = {r["checkpoint"]: r for r in main_rows}
    for k, (pk, pd) in PARENT.items():
        p = ladder(rung_values(ST / "B3" / f"base_{pk}_raw_lim"))
        a = m[DISP[k]]
        rows.append({"adapted": DISP[k], "parent": pd, "acad_parent": round(p["Academic"], 2),
                     "acad_adapted_base": a["acad_base"], "acad_adapted_repaired": a["acad_repaired_mean"],
                     "adaptation_gain": round(a["acad_base"] - p["Academic"], 2),
                     "repaired_minus_parent": round(a["acad_repaired_mean"] - p["Academic"], 2),
                     **{f"parent_{t}": round(p[t], 2) for t in TASKS}})
    ia.write(OUT / "parents_vs_adapted.csv", rows)
    return rows




def ifeval_load(root, name):
    f = glob.glob(f"{root}/{name}/*/samples_leaderboard_ifeval_*.json*")
    assert len(f) == 1, (name, f)
    out = {}
    for line in open(f[0], encoding="utf-8"):
        r = json.loads(line)
        out[r["doc_id"]] = {"pls": float(r["prompt_level_strict_acc"]), "pll": float(r["prompt_level_loose_acc"])}
    return out




def ifeval():
    rows, pv = [], {}
    for k, d in DISP.items():
        b = ifeval_load(ST / "B8", f"base_{k}_ifeval")
        root = ST / "RoPEfix/B8" if k in AFFECTED else ST / "B8"
        reps = [ifeval_load(root, f"{k}_4kv2_s{s}_ifeval") for s in range(3)]
        ids = sorted(b)
        assert len(ids) == 541 and all(sorted(r) == ids for r in reps)
        row = {"checkpoint": d, "rope_affected": k in AFFECTED}
        for m, lab in (("pls", "prompt_strict"), ("pll", "prompt_loose")):
            dl = [[r[i][m] - b[i][m] for i in ids] for r in reps]
            lo, hi = two_level_ci(dl)
            p = signflip_p([mean(c) for c in zip(*dl)], n_perm=10000)
            row[f"base_{lab}"] = round(100 * mean([b[i][m] for i in ids]), 2)
            row[f"rep_{lab}"] = round(100 * mean([mean([r[i][m] for i in ids]) for r in reps]), 2)
            row[f"d_{lab}"] = round(100 * mean([mean(x) for x in dl]), 2)
            row[f"d_{lab}_ci"] = f"[{100 * lo:.2f}, {100 * hi:.2f}]"
            row[f"d_{lab}_per_seed"] = "|".join(f"{100 * mean(x):+.2f}" for x in dl)
            row[f"p_{lab}"] = round(p, 5)
            if lab == "prompt_strict":
                pv[d] = p
        rows.append(row)
    adj = holm(pv)
    for r in rows:
        r["holm_p_prompt_strict"] = round(adj[r["checkpoint"]], 5)
    ia.write(OUT / "ifeval.csv", rows)
    return rows




if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    mr, tr = main8()
    for r in mr:
        print(r)
    print()
    for r in chat():
        print(r)
    print()
    for r in parents(mr):
        print({k: v for k, v in r.items() if not k.startswith("parent_")})
    print()
    for r in ifeval():
        print(r["checkpoint"], r["base_prompt_strict"], r["rep_prompt_strict"], r["d_prompt_strict"],
              r["d_prompt_strict_ci"], r["d_prompt_strict_per_seed"], r["holm_p_prompt_strict"])
    print()
    for r in gsm_flex():
        print(r)



