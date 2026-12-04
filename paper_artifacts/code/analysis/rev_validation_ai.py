#!/usr/bin/env python3
"""Evaluator consistency check against an AI annotation (no human labels; Reviewer 2, item 2).


The 256 stratified controlled-path responses (REV/human_validation) were labelled by two runs (A, B) of one large
language model following GUIDELINES.md, blind to the evaluator's verdicts and model identity. The AI reference label
of a judgment is the label on which A and B agree; judgments where they differ or answer '?' are excluded.


The evaluator labels are recomputed from the scored runs, with German runs read from their amendment-A1 rescoring
(rev_eval_amendment.py); agreement with the labels before A1 is reported alongside. Policy P1 (Romanian adversarial
budget requirement not scored) is not applied here: it changes which requirements count, not how a requirement is
judged, and the AI annotation judged the budget requirement too.


This is agreement with another automated judge, not accuracy against human judgment: errors shared by the evaluator
and the AI annotation go undetected. Writes REV/validation_ai/validation_ai_only.{csv,json} and
revision/tables/validation.tex.
"""
from __future__ import annotations


import csv
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rev_stats as rs  # noqa: E402
from rev_validation_hybrid import (HV, REPO, V, ai_label, boot, judgments, kappa, load_ai, load_key,  # noqa: E402
                                   load_sheet)


F = HERE.parent
GROUPS = ["B_repair/rescored", "B3/rescored", "R1_xling/rescored", "B2/rescored"]
NAMES = {"J": "$J$ (task fully solved)", "S": "$S$ (keys and types)", "R0": "$R_0$ (valid as written)",
         "Rr": "$R_r$ (recoverable)", "requirement": "Individual requirements", "QA": "Factual answer"}




def run_record(run, iid):
    for g in GROUPS:
        d = F / g / run
        if (d / "summary.json").exists():
            d = rs.resolve_dir(d)
            for line in open(d / "per_instance.jsonl", encoding="utf-8"):
                r = json.loads(line)
                if r["instance_id"] == iid:
                    return r, json.load(open(d / "summary.json"))["split"], rs.lang_of(d)
    raise FileNotFoundError(run)




def corrected(sheet_row, key_row):
    """jkey -> evaluator label after amendment A1."""
    r, split, lang = run_record(key_row["run"], key_row["instance_id"])
    by_id = {c["id"]: c for c in r["constraints"]}
    out = {"R0": int(r["raw_ok"]), "Rr": int(r["parse_stage"] in ("raw", "normalized", "repaired")),
           "S": int(r["schema"]), "J": int(r["joint"])}
    for i in range(1, 11):
        rid = sheet_row[f"req{i}_id"]
        if rid and key_row[f"eval_req{i}"] != "":
            c = by_id[rid]
            out[f"req{i}"] = int(c["satisfied"])
    if key_row["family"] == "fact":
        out["QA"] = int(bool(r["QA"]))
    return out




def category(r):
    """Deterministic cause of an evaluator-fail / AI-pass disagreement, from the evaluator's own record."""
    if r["parse_stage"] == "invalid":
        return "JSON not recoverable by json-repair"
    if r["family"] == "fact":
        return "answer not an exact expected value or alias" if r["schema"] else "answer key other than 'answer'"
    if any(c["check_fn"] == "check_valid_entity_ids" and not c["satisfied"] for c in r["constraints"]):
        return "entity name not an exact name or alias"
    return "other"




def main():
    sheet, key = load_sheet(), load_key()
    A, B = load_ai("A"), load_ai("B")
    units_new, units_old, cond, excluded, ab = {}, {}, {}, 0, []
    cats = {"J": {}, "QA": {}}
    for item in sheet:
        new = corrected(sheet[item], key[item])
        k = key[item]
        c = f"{k['lang'].upper()} {k['split']}"
        for jk, _, old in judgments(sheet[item], k):
            a, b = ai_label(A[item], jk), ai_label(B[item], jk)
            if a is not None and b is not None:
                ab.append((a, b))
            if a is None or b is None or a != b:
                excluded += 1
                continue
            g = "requirement" if jk.startswith("req") else jk
            units_old.setdefault(g, {}).setdefault(item, []).append((a, old))
            units_new.setdefault(g, {}).setdefault(item, []).append((a, new[jk]))
            if jk in cats and a != new[jk]:
                cat = category(run_record(k["run"], k["instance_id"])[0]) if a == 1 else "evaluator passes, AI fails"
                cats[jk][cat] = cats[jk].get(cat, 0) + 1
            if jk == "J":
                cond.setdefault(c, []).append((a, new[jk], old))
    agree = lambda s: sum(x == y for x, y in s) / len(s)
    rows = []
    for g in ("J", "S", "R0", "Rr", "requirement", "QA"):
        un, uo = list(units_new[g].values()), list(units_old[g].values())
        pn, po = [p for u in un for p in u], [p for u in uo for p in u]
        rows.append({"judgment": g, "n": len(pn), "agreement_before": round(agree(po), 3),
                     "agreement": round(agree(pn), 3), "agreement_ci": "[%.3f, %.3f]" % boot(un, agree),
                     "kappa": round(kappa(pn), 3), "kappa_ci": "[%.3f, %.3f]" % boot(un, kappa),
                     "eval_pass_ai_fail": sum(1 for ai, ev in pn if ev == 1 and ai == 0),
                     "eval_fail_ai_pass": sum(1 for ai, ev in pn if ev == 0 and ai == 1),
                     "disagreements_before": sum(1 for ai, ev in po if ai != ev)})
    # population-weighted J agreement: sampling strata are the evaluator's original J verdicts (design weights)
    cells = json.loads((HV / "sample_manifest.json").read_text())["cells"]
    num = den = 0.0
    for item in sheet:
        k = key[item]
        hit = [p for p in units_new["J"].get(item, [])]
        if not hit:
            continue
        cc = cells[f"{k['split']}|{k['lang']}|{k['family']}|J={k['eval_J']}"]
        w = cc["pool"] / cc["sampled"]
        num += w * (hit[0][0] == hit[0][1])
        den += w
    nums = {"n_items": len(sheet), "AI_A_vs_B_agreement": round(agree(ab), 4), "AI_A_vs_B_kappa": round(kappa(ab), 3),
            "judgments_total": sum(len(judgments(sheet[i], key[i])) for i in sheet),
            "excluded_AI_disagree_or_unsure": excluded,
            "J_agreement_population_weighted": round(num / den, 3), "disagreement_causes": cats,
            "J_by_condition": {c: {"n": len(v), "agreement_before": round(sum(a == o for a, _, o in v) / len(v), 3),
                                   "agreement": round(sum(a == e for a, e, _ in v) / len(v), 3)}
                               for c, v in sorted(cond.items())},
            "rows": rows}
    with open(V / "validation_ai_only.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (V / "validation_ai_only.json").write_text(json.dumps(nums, indent=1) + "\n")
    tex = []
    for r in rows:
        lo, hi = r["kappa_ci"][1:-1].split(", ")
        tex.append(" & ".join([NAMES[r["judgment"]], str(r["n"]), f"{r['agreement_before']:.3f}", f"{r['agreement']:.3f}",
                               f"{r['kappa']:.3f}\\,\\ci{{{lo}}}{{{hi}}}", str(r["eval_pass_ai_fail"]),
                               str(r["eval_fail_ai_pass"])]) + " \\\\")
    out_tex = REPO / "revision/tables/validation.tex"
    out_tex.parent.mkdir(parents=True, exist_ok=True)
    out_tex.write_text("\n".join(tex) + "\n", encoding="utf-8")
    print(json.dumps(nums, indent=1))




if __name__ == "__main__":
    main()



