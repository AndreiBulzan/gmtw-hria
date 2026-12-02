"""REV -- what the repair gain is made of (Reviewer 1, comment 3b).


Per checkpoint x split, from the controlled-pipeline base run and the three retrained repair seeds
(B_repair/rescored), with seeds averaged per task:
  * J gain split by the baseline item state: items whose baseline selected object failed the schema
    (S_base = 0; "format-limited") vs items whose baseline already had a conforming object (S_base = 1;
    "task-limited"). The two components add up to dJ.
  * dT and dJ restricted to tasks where the baseline already had S = 1 (two-level CI, sign-flip p).
  * dJ0 (strict policy: J with R0 = 1).
  * Baseline failure stages: R0 fail, Rq fail, Rr fail, S fail (after recovery), T < 1 with S = 1.
Also a counterfactual for RoMistral-7B-SFT's factual items: rename a translated answer key ("raspuns")
to the expected "answer" and rescore, to separate key/schema failure from missing knowledge.


Writes REV/repair_decomposition.csv, REV/romistral_sft_fact_counterfactual.json.
"""
from __future__ import annotations


import json
import pathlib
import re
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import interim_analysis as ia  # noqa: E402
from fstats import mean, signflip_p, two_level_ci  # noqa: E402
from rev_stats import ADAPTED8, NAMES, RES, load  # noqa: E402


F = HERE.parent
REPO = HERE.parents[2]
R = F / "B_repair/rescored"




def decomp():
    rows = []
    for k in ADAPTED8:
        for split in ("standard", "adversarial"):
            b = load(R / f"base_{k}_{split}")
            seeds = [load(R / f"{k}_4kv2_s{s}_{split}") for s in range(3)]
            ids = sorted(b)
            n = len(ids)
            rep = {i: {m: mean([s[i][m] for s in seeds]) for m in ("T", "J", "J0", "S", "R0")} for i in ids}
            s0 = [i for i in ids if b[i]["S"] == 0]
            s1 = [i for i in ids if b[i]["S"] == 1]
            dJ = mean([rep[i]["J"] - b[i]["J"] for i in ids])
            comp_fmt = sum(rep[i]["J"] - b[i]["J"] for i in s0) / n
            comp_task = sum(rep[i]["J"] - b[i]["J"] for i in s1) / n
            row = {"checkpoint": NAMES[k][0], "split": split, "n": n,
                   "base_R0_fail": round(mean([1 - b[i]["R0"] for i in ids]), 4),
                   "base_Rq_fail": round(mean([1 - b[i]["Rq"] for i in ids]), 4),
                   "base_Rr_fail": round(mean([1 - b[i]["Rr"] for i in ids]), 4),
                   "base_S_fail": round(len(s0) / n, 4),
                   "base_S1_task_fail": round(sum(1 for i in s1 if b[i]["T"] < 1) / n, 4),
                   "dJ": round(dJ, 4), "dJ_from_base_S0": round(comp_fmt, 4), "dJ_from_base_S1": round(comp_task, 4),
                   "share_from_base_S0": round(comp_fmt / dJ, 3) if dJ > 0.005 else "",
                   "dJ0": round(mean([rep[i]["J0"] - b[i]["J0"] for i in ids]), 4),
                   "base_J0": round(mean([b[i]["J0"] for i in ids]), 4), "rep_J0": round(mean([rep[i]["J0"] for i in ids]), 4),
                   "n_base_S1": len(s1)}
            for m in ("T", "J"):
                dl = [[s[i][m] - b[i][m] for i in s1] for s in seeds]
                lo, hi = two_level_ci(dl)
                row[f"d{m}_on_base_S1"] = round(mean([mean(x) for x in dl]), 4)
                row[f"d{m}_on_base_S1_ci"] = f"[{lo:.4f}, {hi:.4f}]"
                row[f"d{m}_on_base_S1_p"] = float(f"{signflip_p([mean(c) for c in zip(*dl)]):.3g}")
            rows.append(row)
    ia.write(RES / "repair_decomposition.csv", rows)
    return rows




def mistral_sft_counterfactual():
    sys.path.insert(0, str(REPO / "repair_study/rescoring/code"))
    from rescore import Instance, score  # noqa: E402
    worlds = {json.loads(l)["instance_id"]: json.loads(l)
              for l in open(REPO / "repair_study/rescoring/inputs/v0_DE_test.jsonl", encoding="utf-8")}
    ret = set((REPO / "repair_study/rescoring/cohorts/standard_retained_ids.txt").read_text().split())
    outs = {json.loads(l)["instance_id"]: json.loads(l)["output"]
            for l in open(F / "B_repair/gmtw/base_romistral-sft_500_outputs.jsonl", encoding="utf-8")}
    key = re.compile(r'([\"\u201e\u201c\u201d])r[aă]spuns(ul)?([\"\u201d\u201c])', re.IGNORECASE)
    n = renamed = qa0 = qa1 = 0
    for iid, o in outs.items():
        if iid not in ret or not iid.startswith("fact_"):
            continue
        n += 1
        inst = Instance.from_dict(worlds[iid])
        qa0 += bool(score(inst, o)["QA"])
        o2, c = key.subn(lambda m: f'{m.group(1)}answer{m.group(3)}', o)
        renamed += c > 0
        qa1 += bool(score(inst, o2)["QA"])
    res = {"n_fact_items": n, "items_with_translated_answer_key": renamed, "QA_as_scored": qa0,
           "QA_after_renaming_key_to_answer": qa1,
           "note": "Counterfactual only; the evaluator does not accept translated answer keys."}
    (F / "REV/romistral_sft_fact_counterfactual.json").write_text(json.dumps(res, indent=1))
    return res




if __name__ == "__main__":
    for r in decomp():
        print({k: v for k, v in r.items() if not k.endswith("_ci")})
    print(mistral_sft_counterfactual())



