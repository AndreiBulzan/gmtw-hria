"""REV -- LaTeX table bodies for the revised manuscript and supplement, generated from REV/*.csv.


Writes revision/tables/<name>.tex (tabular rows only, between \\midrule and \\bottomrule) and
revision/tables/numbers.json (scalars quoted in the text). build_manuscript.py splices the rows into
manuscript_revised.tex / supplementary.tex at the %%TABLE:<name>%% markers.
"""
from __future__ import annotations


import csv
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
F = HERE.parent
REV = F / "REV"
OUT = HERE.parents[2] / "revision/tables"
NUM = {}


DIAG9 = ["Llama-3.1-8B-Instruct", "Gemma-2-9B-it", "Gemma-7B-it", "RoGemma-7B-DPO", "RoGemma2-9B-DPO",
         "RoLlama2-7B-Inst", "RoLlama3-8B-DPO", "RoLlama3.1-8B-DPO", "RoMistral-7B-DPO"]
CTRL12 = ["Llama-3.1-8B-Instruct", "Meta-Llama-3-8B-Instruct", "Gemma-2-9B-it", "Gemma-7B-it", "RoGemma-7B-DPO",
          "RoGemma2-9B-DPO", "RoGemma2-9B-SFT", "RoLlama2-7B-Inst", "RoLlama3-8B-DPO", "RoLlama3.1-8B-DPO",
          "RoMistral-7B-DPO", "RoMistral-7B-SFT"]
REP8 = ["RoLlama3.1-8B-DPO", "RoLlama3-8B-DPO", "RoGemma2-9B-DPO", "RoGemma2-9B-SFT", "RoMistral-7B-DPO",
        "RoMistral-7B-SFT", "RoLlama2-7B-Inst", "RoGemma-7B-DPO"]
SHORT = {"Llama-3.1-8B-Instruct": "Llama-3.1-8B-Inst", "Meta-Llama-3-8B-Instruct": "Llama-3-8B-Inst"}
PARENT_OF = {"RoLlama3.1-8B-DPO": "Llama-3.1-8B-Instruct", "RoLlama3-8B-DPO": "Meta-Llama-3-8B-Instruct",
             "RoGemma2-9B-DPO": "Gemma-2-9B-it", "RoGemma2-9B-SFT": "Gemma-2-9B-it"}




def rows(name):
    return list(csv.DictReader(open(REV / name, encoding="utf-8")))




def ci(s, scale=1.0, nd=3, sign=False):
    lo, hi = (float(x) * scale for x in s.strip("[]").split(","))
    f = f"{{:+.{nd}f}}" if sign else f"{{:.{nd}f}}"
    return "\\ci{" + f.format(lo) + "}{" + f.format(hi) + "}"




def pct(x, nd=1):
    return f"{100 * float(x):.{nd}f}"




def p_fmt(p):
    p = float(p)
    if p < 0.001:
        return "$<$0.001"
    return f"{p:.3f}"




def sh(n):
    return SHORT.get(n, n)




def write(name, lines):
    OUT.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines) + "\n"
    for z in ("0.0", "0.00", "0.000"):
        text = text.replace(f"$-{z}$", f"${z}$").replace(f"$+{z}$", f"${z}$")
    (OUT / f"{name}.tex").write_text(text, encoding="utf-8")




def t_levels(src, names, split, name, with_qa=True):
    lv = {(r["checkpoint"], r["split"], r["lang"]): r for r in rows(src)}
    out = []
    for n in names:
        r = lv.get((n, split, "ro"))
        if not r:
            continue
        cells = [sh(n), f"{float(r['T']):.3f}\\,{ci(r['T_ci'])}", pct(r["R0"]), pct(r["Rq"]), pct(r["Rr"]), pct(r["S"]),
                 f"{pct(r['J'])}\\,{ci(r['J_ci'], 100, 1)}", pct(r["J0"])]
        if with_qa:
            cells.append(f"{100 * float(r['QA']):.0f}" if r.get("QA") else "--")
        out.append(" & ".join(cells) + " \\\\")
    write(name, out)




def t_ctrl_contrasts():
    t = [r for r in rows("tests_controlled.csv") if r["family"] == "controlled: parent-vs-adapted"]
    by = {(r["contrast"], r["split"], r["lang"], r["metric"]): r for r in t}
    out = []
    cond = [("standard", "ro", "RO"), ("standard", "en", "EN"), ("standard", "de", "DE"), ("adversarial", "ro", "RO adv.")]
    pairs = [("RoLlama3.1-8B-DPO", "Llama-3.1-8B-Instruct", "Llama-3.1 (DPO)"), ("RoLlama3-8B-DPO", "Meta-Llama-3-8B-Instruct", "Llama-3 (DPO)"),
             ("RoGemma2-9B-DPO", "Gemma-2-9B-it", "Gemma-2 (DPO)"), ("RoGemma2-9B-SFT", "Gemma-2-9B-it", "Gemma-2 (SFT)")]
    for a, p, lab in pairs:
        first = True
        for split, lang, cl in cond:
            c = f"{a} - {p}"
            T, R0, J = (by.get((c, split, lang, m)) for m in ("T", "R0", "J"))
            if not T:
                continue
            t_ci = "[" + T["ci_lo"] + ", " + T["ci_hi"] + "]"
            j_ci = "[" + J["ci_lo"] + ", " + J["ci_hi"] + "]"
            out.append(" & ".join([lab if first else "", cl,
                                   f"${float(T['delta']):+.3f}$\\,{ci(t_ci, sign=True)}",
                                   f"${100 * float(R0['delta']):+.1f}$",
                                   f"${100 * float(J['delta']):+.1f}$\\,{ci(j_ci, 100, 1, True)}",
                                   p_fmt(J["holm_p"])]) + " \\\\")
            first = False
        if lab != pairs[-1][2]:
            out.append("\\addlinespace")
    write("ctrl_contrasts", out)
    NUM["ctrl_contrast_family_size"] = t[0]["family_size"]
    NUM["ctrl_contrasts_J_sig"] = sum(1 for r in t if r["metric"] == "J" and float(r["holm_p"]) < 0.05)
    NUM["ctrl_contrasts_J_n"] = sum(1 for r in t if r["metric"] == "J")
    NUM["ctrl_contrasts_all_sig"] = sum(1 for r in t if float(r["holm_p"]) < 0.05)
    NUM["ctrl_contrasts_n"] = len(t)




def t_xling(src_levels, src_tests, fam, names, name):
    lv = {(r["checkpoint"], r["split"], r["lang"]): r for r in rows(src_levels)}
    ts = {r["contrast"].replace(" EN - RO", ""): r for r in rows(src_tests) if r["family"] == fam}
    out = []
    for n in names:
        if (n, "standard", "en") not in lv:
            continue
        g = lambda l, m: lv[(n, "standard", l)][m]
        d = ts[n]
        out.append(" & ".join([sh(n), f"{float(g('ro', 'T')):.3f}", f"{float(g('en', 'T')):.3f}", f"{float(g('de', 'T')):.3f}",
                               f"${float(d['delta']):+.3f}$\\,\\ci{{{float(d['ci_lo']):+.3f}}}{{{float(d['ci_hi']):+.3f}}}",
                               p_fmt(d["holm_p"]),
                               f"{100 * float(g('ro', 'QA')):.0f}", f"{100 * float(g('en', 'QA')):.0f}",
                               f"{100 * float(g('de', 'QA')):.0f}"]) + " \\\\")
    write(name, out)




def t_did(src, fam, name):
    out = []
    for r in rows(src):
        if r["family"] != fam:
            continue
        out.append(f"{r['contrast'].split(' vs ')[0]} & EN$-$RO vs parent & $T$ & ${float(r['delta']):+.3f}$\\,\\ci{{{float(r['ci_lo']):+.3f}}}{{{float(r['ci_hi']):+.3f}}} & sign-flip & {p_fmt(r['holm_p'])} \\\\")
    write(name, out)




def t_repair_levels(split, name):
    lv = {(r["checkpoint"], r["split"]): r for r in rows("levels_repair.csv")}
    out = []
    for n in REP8:
        r = lv[(n, split)]
        for arm in ("base", "rep"):
            cells = [n if arm == "base" else "", "base" if arm == "base" else "repaired",
                     f"{float(r[f'{arm}_T']):.3f}", pct(r[f"{arm}_R0"]), pct(r[f"{arm}_Rq"]), pct(r[f"{arm}_Rr"]),
                     pct(r[f"{arm}_S"]), pct(r[f"{arm}_J"]), pct(r[f"{arm}_J0"])]
            if split == "standard":
                cells.append(f"{100 * float(r[f'{arm}_QA']):.0f}")
            out.append(" & ".join(cells) + " \\\\")
    write(name, out)
    if split == "standard":
        NUM["rep_R0_min"] = min(100 * float(lv[(n, split)]["rep_R0"]) for n in REP8)
        NUM["rep_R0_max"] = max(100 * float(lv[(n, split)]["rep_R0"]) for n in REP8)
        NUM["base_R0_min"] = min(100 * float(lv[(n, split)]["base_R0"]) for n in REP8)
        NUM["base_R0_max"] = max(100 * float(lv[(n, split)]["base_R0"]) for n in REP8)
        NUM["rep_J_seed_range_max"] = max(100 * float(lv[(n, split)]["rep_J_seed_range"]) for n in REP8)
        NUM["rep_T_seed_range_max"] = max(float(lv[(n, split)]["rep_T_seed_range"]) for n in REP8)




def t_repair_effects():
    tr = {(r["checkpoint"], r["split"], r["metric"]): r for r in rows("tests_repair.csv")}
    dc = {(r["checkpoint"], r["split"]): r for r in rows("repair_decomposition.csv")}
    out = []
    for n in REP8:
        Ts, Js, Ja = tr[(n, "standard", "T")], tr[(n, "standard", "J")], tr[(n, "adversarial", "J")]
        d = dc[(n, "standard")]
        share = d["share_from_base_S0"]
        out.append(" & ".join([
            n, f"${float(Ts['delta']):+.3f}$",
            f"${100 * float(Js['delta']):+.1f}$\\,{ci(Js['two_level_ci'], 100, 1, True)}", p_fmt(Js["holm_p"]),
            f"${100 * float(Ja['delta']):+.1f}$\\,{ci(Ja['two_level_ci'], 100, 1, True)}", p_fmt(Ja["holm_p"]),
            f"${100 * float(d['dJ0']):+.1f}$",
            (f"{100 * float(share):.0f}\\%" if share not in ("", None) else "--"),
            f"${float(d['dT_on_base_S1']):+.3f}$"]) + " \\\\")
    write("repair_effects", out)
    t = rows("tests_repair.csv")
    fam = [r for r in t if r["family"] == "repair: T and J, both splits"]
    NUM["repair_family_size"] = fam[0]["family_size"]
    NUM["repair_T_sig"] = sum(1 for r in fam if r["metric"] == "T" and float(r["holm_p"]) < 0.05 and float(r["delta"]) > 0)
    NUM["repair_J_sig"] = sum(1 for r in fam if r["metric"] == "J" and float(r["holm_p"]) < 0.05 and float(r["delta"]) > 0)
    std = [r for r in fam if r["split"] == "standard"]
    NUM["dT_std_min"] = min(float(r["delta"]) for r in std if r["metric"] == "T")
    NUM["dT_std_max"] = max(float(r["delta"]) for r in std if r["metric"] == "T")
    NUM["dJ_std_min"] = min(100 * float(r["delta"]) for r in std if r["metric"] == "J")
    NUM["dJ_std_max"] = max(100 * float(r["delta"]) for r in std if r["metric"] == "J")




def t_alternatives():
    b5 = {(r["checkpoint"], r["split"]): r for r in rows_f(F / "B5/B5_vs_free.csv")}
    key = {"RoLlama3.1-8B-DPO": "rollama31-dpo", "RoLlama3-8B-DPO": "rollama3-dpo", "RoGemma2-9B-DPO": "rogemma2-dpo",
           "RoGemma2-9B-SFT": "rogemma2-sft", "RoMistral-7B-DPO": "romistral-dpo", "RoMistral-7B-SFT": "romistral-sft",
           "RoLlama2-7B-Inst": "rollama2-sft", "RoGemma-7B-DPO": "rogemma-dpo"}
    jsbn = {"RoLlama2-7B-Inst": "RoLlama2-7B"}
    jsb = {(r["prompt_format"].split(" ")[0], r["checkpoint"], r["subset"]): r for r in rows_f(F / "JSB/JSB_matched_deltas.csv")}
    lv = {(r["checkpoint"], r["split"], r["lang"]): r for r in rows("levels_controlled.csv")}
    ife = {r["checkpoint"]: r for r in rows("ifeval.csv")}
    out = []
    for n in REP8:
        b = b5[(key[n], "standard")]
        par = PARENT_OF.get(n)
        pj = pct(lv[(par, "standard", "ro")]["J"]) if par else "--"
        jn = jsbn.get(n, n)
        jo, ef = jsb[("JSON-only", jn, "nontrivial_1210")], jsb[("explanation-first", jn, "nontrivial_1210")]
        e = ife[n]
        out.append(" & ".join([n, pct(b["free_J"]), pct(b["constrained_J"]), pct(b["repaired_J_mean3"]), pj,
                               f"{float(jo['base_pct']):.1f}$\\to${float(jo['repaired_pct_mean']):.1f}",
                               f"{float(ef['base_pct']):.1f}$\\to${float(ef['repaired_pct_mean']):.1f}",
                               f"${float(e['d_prompt_strict']):+.1f}$\\,{ci(e['d_prompt_strict_ci'], 1, 1, True)}",
                               p_fmt(e["holm_p_prompt_strict"])]) + " \\\\")
    write("alternatives", out)




def rows_f(p):
    return list(csv.DictReader(open(p, encoding="utf-8")))




def t_academic():
    ac = {r["checkpoint"]: r for r in rows("academic_main8.csv")}
    ch = {r["checkpoint"]: r for r in rows("academic_chat.csv")}
    pa = {r["adapted"]: r for r in rows("parents_vs_adapted.csv")}
    out = []
    for n in REP8:
        a = ac[n]
        p = pa.get(n)
        out.append(" & ".join([n + ("$^{\\dagger}$" if a["rope_affected"] == "True" else ""), f"{float(a['acad_base']):.2f}",
                               f"{float(a['acad_repaired_mean']):.2f}", f"${float(a['delta_mean']):+.2f}$",
                               " / ".join(f"{float(x):+.2f}" for x in a["delta_per_seed"].split("|")),
                               f"${float(ch[n]['delta_chat_s0']):+.2f}$",
                               f"{float(p['acad_parent']):.2f}" if p else "--"]) + " \\\\")
    write("academic", out)
    NUM["acad_delta_min"] = min(float(ac[n]["delta_mean"]) for n in REP8)
    NUM["acad_delta_max"] = max(float(ac[n]["delta_mean"]) for n in REP8)




def t_academic_tasks():
    tr = rows("academic_per_task.csv")
    by = {}
    for r in tr:
        by.setdefault(r["checkpoint"], {})[r["task"]] = r
    out = []
    for n in REP8:
        cells = [n]
        for t in ("ARC", "MMLU", "Winogrande", "HellaSwag", "GSM8k", "TruthfulQA"):
            r = by[n][t]
            cells.append(f"{float(r['base']):.1f} / ${float(r['delta_mean']):+.1f}$")
        out.append(" & ".join(cells) + " \\\\")
    write("academic_tasks", out)




def t_gsm():
    out = []
    for r in rows("gsm8k_flex.csv"):
        if r["template"] == "raw" and r["seed"] != "s0":
            continue
        out.append(" & ".join([r["checkpoint"], r["template"], r["shots"],
                               f"{r['base_strict']} / {r['rep_strict']}", f"${float(r['d_strict']):+.1f}$",
                               f"{r['base_hybrid']} / {r['rep_hybrid']}", f"${float(r['d_hybrid']):+.1f}$"]) + " \\\\")
    write("gsm8k", out)




def t_chat():
    out = []
    for r in rows("academic_chat.csv"):
        out.append(" & ".join([r["checkpoint"], r["acad_base_chat"], r["acad_rep_s0_chat"], f"${float(r['delta_chat_s0']):+.2f}$"] +
                              [f"${float(r[f'd_{t}']):+.1f}$" for t in ("ARC", "MMLU", "Winogrande", "HellaSwag", "GSM8k", "TruthfulQA")]) + " \\\\")
    write("academic_chat", out)




def t_arch_contrasts():
    out = []
    for r in rows("tests_archived.csv"):
        if r["family"] != "archived: parent-vs-adapted":
            continue
        lang = r["lang"].upper() + (" adv." if r["split"] == "adversarial" else "")
        scale, nd = (1, 3) if r["metric"] == "T" else (100, 1)
        out.append(" & ".join([r["contrast"].split(" - ")[0], lang, {"T": "$T$", "R0": "$R_0$", "J": "$J$"}[r["metric"]],
                               f"${scale * float(r['delta']):+.{nd}f}$\\,\\ci{{{scale * float(r['ci_lo']):+.{nd}f}}}{{{scale * float(r['ci_hi']):+.{nd}f}}}",
                               r["test"], p_fmt(r["holm_p"])]) + " \\\\")
    write("arch_contrasts", out)




def t_family():
    import json as _j
    out = []
    names = {"p-llama31-it": "Llama-3.1-8B-Inst", "rollama31-dpo": "RoLlama3.1-8B-DPO", "p-llama3-it": "Llama-3-8B-Inst",
             "rollama3-dpo": "RoLlama3-8B-DPO", "p-gemma2-it": "Gemma-2-9B-it", "rogemma2-dpo": "RoGemma2-9B-DPO",
             "rogemma2-sft": "RoGemma2-9B-SFT"}
    for k, n in names.items():
        d = (F / "B3/rescored" / f"base_{k}_standard") if k.startswith("p-") else (F / "B_repair/rescored" / f"base_{k}_standard")
        fam = {}
        for line in open(d / "per_instance.jsonl", encoding="utf-8"):
            r = _j.loads(line)
            if r["eligible"]:
                fam.setdefault(r["family"], []).append((r["T"], float(r["joint"])))
        for f in ("travel", "schedule", "fact", "recipe"):
            v = fam[f]
            out.append(f"{n} & {f} & {len(v)} & {sum(x for x, _ in v) / len(v):.3f} & {100 * sum(y for _, y in v) / len(v):.1f} \\\\")
    write("family", out)




def t_feas():
    s = json.load(open(REV / "feasibility/summary.json"))
    for sp in ("standard", "adversarial"):
        NUM[f"feas_{sp}_witness"] = s[sp]["witness"]
        NUM[f"feas_{sp}_n"] = s[sp]["n"]
        NUM[f"feas_{sp}_empirical"] = s[sp]["empirical_J1"]
    ex = json.load(open(REV / "feasibility/excluded_infeasible_check.json"))
    NUM["feas_excluded_infeasible_exhausted"] = sum(1 for r in ex if r["status"] == "exhausted")




def t_validation():
    v = REV / "validation_ai"
    if not (v / "validation_ai_only.json").exists():
        return
    d = json.load(open(v / "validation_ai_only.json"))
    row = {r["judgment"]: r for r in d["rows"]}
    NUM["val_n_items"] = d["n_items"]
    NUM["val_judgments"] = f"{d['judgments_total']:,}"
    NUM["val_excluded"] = d["excluded_AI_disagree_or_unsure"]
    NUM["val_AB_agree"] = f"{100 * d['AI_A_vs_B_agreement']:.1f}\\%"
    NUM["val_J_n"] = row["J"]["n"]
    NUM["val_J_agree_before"] = f"{row['J']['agreement_before']:.3f}"
    NUM["val_J_agree"] = f"{row['J']['agreement']:.3f}"
    lo, hi = row["J"]["kappa_ci"][1:-1].split(", ")
    NUM["val_J_kappa"] = f"{row['J']['kappa']:.2f} [{float(lo):.2f}, {float(hi):.2f}]"
    NUM["val_J_weighted"] = f"{d['J_agreement_population_weighted']:.3f}"
    NUM["val_DE_J_before"] = f"{d['J_by_condition']['DE standard']['agreement_before']:.3f}"
    NUM["val_DE_J"] = f"{d['J_by_condition']['DE standard']['agreement']:.3f}"
    NUM["val_J_pass_fail"] = row["J"]["eval_pass_ai_fail"]
    NUM["val_J_fail_pass"] = row["J"]["eval_fail_ai_pass"]
    jc, qc = d["disagreement_causes"]["J"], d["disagreement_causes"]["QA"]
    NUM["val_J_cause_answer"] = jc.get("answer not an exact expected value or alias", 0)
    NUM["val_J_cause_entity"] = jc.get("entity name not an exact name or alias", 0)
    NUM["val_J_cause_json"] = jc.get("JSON not recoverable by json-repair", 0)
    NUM["val_QA_agree"] = f"{row['QA']['agreement']:.3f}"
    NUM["val_QA_fail_pass"] = row["QA"]["eval_fail_ai_pass"]
    NUM["val_QA_cause_key"] = qc.get("answer key other than 'answer'", 0)
    NUM["val_QA_cause_form"] = qc.get("answer not an exact expected value or alias", 0)
    NUM["val_req_pass_fail"] = row["requirement"]["eval_pass_ai_fail"]
    NUM["val_req_fail_pass"] = row["requirement"]["eval_fail_ai_pass"]




def t_inventory():
    out = []
    for r in rows("model_inventory.csv"):
        out.append(" & ".join([r["repo_id"].replace("_", "\\_"), f"\\texttt{{{r['commit'][:12]}}}",
                               f"\\texttt{{{r['tokenizer_sha256'][:12]}}}", f"\\texttt{{{r['chat_template_sha256'][:12]}}}"]) + " \\\\")
    write("inventory", out)




def t_provenance():
    out, seen = [], set()
    for r in rows_f(F / "A3/A3_dataset_provenance.csv"):
        if r["limit"] != "2000" or r["task"] in seen:
            continue
        seen.add(r["task"])
        out.append(" & ".join([r["task"], f"\\texttt{{{r['dataset_path'].replace('_', '\\_')}}}", r["eval_split"], r["fewshot_split"].replace(" (implicit)", "$^{*}$"),
                               r["docs_original"], r["docs_effective"], r["metric"].split(",")[0].replace("_", "\\_") +
                               (" (strict)" if "strict" in r["metric"] else "")]) + " \\\\")
    write("provenance", out)




def t_retrain():
    ac = {r["checkpoint"]: r for r in rows("academic_main8.csv")}
    paper_rep_j = {"RoLlama3.1-8B-DPO": 56.2, "RoGemma2-9B-DPO": 64.8, "RoGemma2-9B-SFT": 65.8, "RoLlama3-8B-DPO": 50.5,
                   "RoMistral-7B-DPO": 54.6, "RoMistral-7B-SFT": 57.2, "RoLlama2-7B-Inst": 40.4, "RoGemma-7B-DPO": 45.8}
    lv = {(r["checkpoint"], r["split"]): r for r in rows("levels_repair.csv")}
    out = []
    for n in REP8:
        a = ac[n]
        d = a.get("retrained_s0_minus_original_s0", "")
        out.append(" & ".join([n, f"{paper_rep_j[n]:.1f}", pct(lv[(n, 'standard')]["rep_J"]),
                               (f"${float(d):+.2f}$" if d not in ("", None) else "n/a$^{\\dagger}$")]) + " \\\\")
    write("retrain", out)




def t_rep_vs_parent():
    out = []
    disp = {"rollama31-dpo": "RoLlama3.1-8B-DPO", "rollama3-dpo": "RoLlama3-8B-DPO", "rogemma2-dpo": "RoGemma2-9B-DPO",
            "rogemma2-sft": "RoGemma2-9B-SFT"}
    for r in rows("repaired_vs_parent.csv"):
        if r["metric"] != "J":
            continue
        out.append(" & ".join([disp[r["adapted_repaired"]], r["split"], pct(r["parent_val"]), pct(r["repaired_val"]),
                               f"${100 * float(r['delta']):+.1f}$\\,{ci(r['ci'], 100, 1, True)}", p_fmt(r["holm_p_J_family8"])]) + " \\\\")
    write("rep_vs_parent", out)




def t_jsb():
    jsb = {(r["prompt_format"].split(" ")[0], r["checkpoint"], r["subset"]): r for r in rows_f(F / "JSB/JSB_matched_deltas.csv")}
    b7 = {}
    for r in rows_f(F / "B7/B7_transfer.csv"):
        b7.setdefault(r["checkpoint"], {}).setdefault(r["arm"].rsplit("_", 1)[0] if r["arm"] != "base" else "base", []).append(r)
    key = {"RoLlama3.1-8B-DPO": "rollama31-dpo", "RoLlama3-8B-DPO": "rollama3-dpo", "RoGemma2-9B-DPO": "rogemma2-dpo",
           "RoGemma2-9B-SFT": "rogemma2-sft", "RoMistral-7B-DPO": "romistral-dpo", "RoMistral-7B-SFT": "romistral-sft",
           "RoLlama2-7B-Inst": "rollama2-sft", "RoGemma-7B-DPO": "rogemma-dpo"}
    out = []
    for n in REP8:
        jn = "RoLlama2-7B" if n == "RoLlama2-7B-Inst" else n
        cells = [n]
        for fmt in ("JSON-only", "explanation-first"):
            for sub in ("nontrivial_1210", "strict_706"):
                r = jsb[(fmt, jn, sub)]
                cells.append(f"${float(r['delta_pts']):+.1f}$")
        g = b7[key[n]]
        m = lambda arm, col: sum(float(x[col]) for x in g[arm]) / len(g[arm])
        cells += [f"{m('base', 'nontrivial_1210_heldout_pct'):.1f}", f"{m('4kv2', 'nontrivial_1210_heldout_pct'):.1f}",
                  f"{m('b7', 'nontrivial_1210_heldout_pct'):.1f}"]
        out.append(" & ".join(cells) + " \\\\")
    write("jsb", out)




def t_sensitivity():
    """Supplementary S13: Romanian adversarial results under policy P1 (primary) and with the budget kept."""
    sens = REV / "sensitivity_budget_kept"
    if not sens.exists():
        return
    rd = lambda base, name: list(csv.DictReader(open(base / name, encoding="utf-8")))
    out = ["\\multicolumn{5}{@{}l}{\\emph{Adapted minus parent, controlled rerun}} \\\\"]
    pairs = [("RoLlama3.1-8B-DPO", "Llama-3.1-8B-Instruct", "Llama-3.1 (DPO)"), ("RoLlama3-8B-DPO", "Meta-Llama-3-8B-Instruct", "Llama-3 (DPO)"),
             ("RoGemma2-9B-DPO", "Gemma-2-9B-it", "Gemma-2 (DPO)"), ("RoGemma2-9B-SFT", "Gemma-2-9B-it", "Gemma-2 (SFT)")]
    get = lambda base: {r["contrast"]: r for r in rd(base, "tests_controlled.csv")
                        if r["family"] == "controlled: parent-vs-adapted" and r["split"] == "adversarial" and r["metric"] == "J"}
    pr, ke = get(REV), get(sens)
    cell = lambda r: (f"${100 * float(r['delta']):+.1f}$\\,{ci('[' + r['ci_lo'] + ', ' + r['ci_hi'] + ']', 100, 1, True)}",
                      p_fmt(r["holm_p"]))
    for a, p, lab in pairs:
        c = f"{a} - {p}"
        out.append(" & ".join([lab, *cell(pr[c]), *cell(ke[c])]) + " \\\\")
    out += ["\\addlinespace", "\\multicolumn{5}{@{}l}{\\emph{Repair, repaired minus base (three-seed mean)}} \\\\"]
    get = lambda base: {r["checkpoint"]: r for r in rd(base, "tests_repair.csv") if r["split"] == "adversarial" and r["metric"] == "J"}
    pr, ke = get(REV), get(sens)
    cell = lambda r: (f"${100 * float(r['delta']):+.1f}$\\,{ci(r['two_level_ci'], 100, 1, True)}", p_fmt(r["holm_p"]))
    for n in REP8:
        out.append(" & ".join([n, *cell(pr[n]), *cell(ke[n])]) + " \\\\")
    write("sens_budget", out)
    lv = lambda base: {r["checkpoint"]: float(r["J"]) for r in rd(base, "levels_controlled.csv")
                       if r["split"] == "adversarial" and r["lang"] == "ro"}
    a, b = lv(REV), lv(sens)
    par, ada = ["Llama-3.1-8B-Instruct", "Meta-Llama-3-8B-Instruct", "Gemma-2-9B-it"], [x for x, _, _ in pairs]
    for tag, d in (("p1", a), ("kept", b)):
        NUM[f"adv_parent_J_{tag}"] = f"{100 * min(d[x] for x in par):.1f}--{100 * max(d[x] for x in par):.1f}"
        NUM[f"adv_adapted_J_{tag}"] = f"{100 * min(d[x] for x in ada):.1f}--{100 * max(d[x] for x in ada):.1f}"




def t_amendment():
    """Counts behind amendment A1 (German displayed names) and policy P1 (Romanian adversarial budget)."""
    import re
    rs = HERE.parents[2] / "repair_study/rescoring"
    chk = json.load(open(REV / "rescored_amended/amendment_check.json"))
    d = [100 * (r["J_after"] - r["J_before"]) for r in chk["german_rescored"]]
    NUM["a1_runs"] = len(d)
    NUM["a1_dJ_range"] = f"{min(d):.1f}--{max(d):.1f}"
    NUM["a1_roen_checked"] = chk["ro_en_checked"]
    NUM["a1_roen_changed"] = len(chk["ro_en_changed"])
    shown = ["Kundengespräch", "Projektbesprechung", "Technischer Workshop", "Joghurt mit Früchten und Granola"]
    keep = set((rs / "cohorts/standard_retained_ids.txt").read_text().split())
    hit = nonfact = 0
    for line in open(rs / "inputs/v0_DE_test.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["instance_id"] in keep and r["world"]["world_type"] != "fact":
            nonfact += 1
            hit += any(re.search(rf"^\s*[•\-]\s+{re.escape(n)}\s+\(", r["prompt_de"], re.M) for n in shown)
    NUM["a1_worlds"], NUM["a1_nonfact"] = hit, nonfact
    keep = set((rs / "cohorts/adversarial_retained_ids.txt").read_text().split())
    bud = hidden = 0
    for line in open(rs / "inputs/hard.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["instance_id"] not in keep or r["world"]["world_type"] != "travel":
            continue
        if any(c["check_fn"] == "check_budget_limit" for c in r["world"]["constraints"] + r["world"].get("goals", [])):
            bud += 1
            paid = [a for a in r["world"]["payload"]["attractions"] if a["cost_lei"] > 0]
            hidden += not any(re.search(rf"{re.escape(a['name'])}[^\n]*\b{a['cost_lei']}\s*lei", r["prompt_ro"], re.I) for a in paid)
    NUM["p1_budget_worlds"], NUM["p1_hidden_worlds"] = bud, hidden




if __name__ == "__main__":
    t_levels("levels_archived.csv", DIAG9, "standard", "arch_std")
    t_levels("levels_archived.csv", DIAG9, "adversarial", "arch_adv", with_qa=False)
    t_levels("levels_controlled.csv", CTRL12, "standard", "ctrl_std")
    t_levels("levels_controlled.csv", CTRL12, "adversarial", "ctrl_adv", with_qa=False)
    t_ctrl_contrasts()
    t_xling("levels_controlled.csv", "tests_controlled.csv", "controlled: EN-RO task compliance", CTRL12, "ctrl_xling")
    t_xling("levels_archived.csv", "tests_archived.csv", "archived: EN-RO task compliance", DIAG9, "arch_xling")
    t_did("tests_controlled.csv", "controlled: difference-in-differences", "ctrl_did")
    t_did("tests_archived.csv", "archived: difference-in-differences", "arch_did")
    t_repair_levels("standard", "repair_levels_std")
    t_repair_levels("adversarial", "repair_levels_adv")
    t_repair_effects()
    t_alternatives()
    t_academic()
    t_academic_tasks()
    t_gsm()
    t_chat()
    t_arch_contrasts()
    t_family()
    t_feas()
    t_validation()
    t_sensitivity()
    t_amendment()
    t_inventory()
    t_provenance()
    t_retrain()
    t_rep_vs_parent()
    t_jsb()
    (OUT / "numbers.json").write_text(json.dumps(NUM, indent=1))
    print(json.dumps(NUM, indent=1))



