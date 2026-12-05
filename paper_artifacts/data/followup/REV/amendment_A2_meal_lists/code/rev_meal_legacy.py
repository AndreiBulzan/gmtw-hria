#!/usr/bin/env python3
"""Amendment A2 for the repair-study runs that are quoted in Supplementary Table S4 but are not in the published
run set: the original repair adapters (8 checkpoints x 3 seeds) and the four corpus ablations on RoLlama3.1-8B-DPO
(3 seeds each), Romanian standard split, as scored in repair_study/scores/rescored/ (read only).


As in rev_meal_corrections.py, every stored recipe record must be reproduced by the frozen evaluator from the saved
response before A2 is applied. Writes legacy_original_adapters.json in this folder.
"""
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rev_meal_amendment as a2  # noqa: E402


REPO = HERE.parents[4]
OLD = REPO / "repair_study/scores/rescored"
OUTS = REPO / "repair_study/scores/gmtw_ro"
KEYS = ("T", "raw_ok", "normalized_ok", "recovered", "schema", "joint", "QA", "parse_stage", "constraints")
CKPT = {"rollama31-dpo": "RoLlama3.1-8B-DPO", "rogemma2-dpo": "RoGemma2-9B-DPO", "rogemma2-sft": "RoGemma2-9B-SFT",
        "rollama3-dpo": "RoLlama3-8B-DPO", "romistral-dpo": "RoMistral-7B-DPO", "romistral-sft": "RoMistral-7B-SFT",
        "rollama2-sft": "RoLlama2-7B-Inst", "rogemma-dpo": "RoGemma-7B-DPO"}
ABL = ("no-a", "no-b", "no-c", "ro-only")




def run_J(d, cohort):
    s = json.loads((d / "summary.json").read_text(encoding="utf-8"))
    src = pathlib.Path(s["input_file"])
    f = OUTS / src.parent.name / src.name
    if a2.sha256(f) != s["input_sha256"]:
        raise ValueError(f"saved responses differ from the scored file: {f}")
    outs = {}
    for line in open(f, encoding="utf-8"):
        r = json.loads(line)
        outs[r[s.get("input_id_field", "instance_id")]] = r[s.get("input_output_field", "output")]
    before, after, changed = [], [], 0
    for line in open(d / "per_instance.jsonl", encoding="utf-8"):
        r = json.loads(line)
        new = r
        if r["family"] == "recipe":
            inst = cohort[r["instance_id"]]
            if any(a2.rso.score(inst, outs[r["instance_id"]])[k] != r[k] for k in KEYS):
                raise ValueError(f"stored record not reproduced: {d} {r['instance_id']}")
            with a2.amended():
                new = a2.rso.score(inst, outs[r["instance_id"]])
        if r["eligible"]:
            before.append(float(r["joint"]))
            after.append(float(new["joint"]))
            changed += r["joint"] != new["joint"]
    return sum(before) / len(before), sum(after) / len(after), changed




def main():
    cohort = a2.rso.load_cohort("standard")[0]
    res = {"amendment": a2.AMENDMENT, "split": "standard", "original_adapters": {}, "ablations_rollama31": {}}
    for k, name in CKPT.items():
        runs = [run_J(OLD / f"{k}_4kv2_s{s}_standard", cohort) for s in range(3)]
        res["original_adapters"][name] = {"J_before": round(sum(r[0] for r in runs) / 3, 4),
                                          "J_after": round(sum(r[1] for r in runs) / 3, 4),
                                          "tasks_changed": [r[2] for r in runs]}
    for a in ABL:
        runs = [run_J(OLD / f"abl_abl-{a}_s{s}_standard", cohort) for s in range(3)]
        res["ablations_rollama31"][a] = {"J_before": round(sum(r[0] for r in runs) / 3, 4),
                                         "J_after": round(sum(r[1] for r in runs) / 3, 4),
                                         "tasks_changed": [r[2] for r in runs]}
    (HERE.parent / "legacy_original_adapters.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))




if __name__ == "__main__":
    main()



