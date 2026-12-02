"""REV -- human validation kit for the corrected evaluator (Reviewer 2, item 2).


Draws a stratified, model-blinded sample of controlled-pipeline outputs and writes
  REV/human_validation/annotation_sheet.csv   what annotators see (no model names, no evaluator verdicts)
  REV/human_validation/answer_key.csv         item -> checkpoint, run, evaluator verdicts (keep from annotators)
  REV/human_validation/sample_manifest.json   frame, strata, seed, counts


Strata: prompt condition (RO standard, EN standard, DE standard, RO adversarial) x task family (4) x
evaluator joint verdict J (0/1) -> 32 cells, 8 items per cell (fewer if the cell is smaller), at most one item
per world per cell, checkpoints drawn round-robin. Frame: base outputs of the 12 checkpoints on the checked
vLLM path plus the repaired seed-0 outputs of the 8 adapted checkpoints (RO only).
"""
from __future__ import annotations


import csv
import json
import pathlib
import random
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rev_stats import ADAPTED8, B2TAG, NAMES  # noqa: E402


F = HERE.parent
REPO = HERE.parents[2]
RS = REPO / "repair_study/rescoring"
OUT = F / "REV/human_validation"
SEED = 20261128
PER_CELL = 8
MAXC = 10




def gen_file(key, split, lang, repaired=False):
    sp = "500" if split == "standard" else "300"
    if repaired:
        return F / "B_repair/gmtw" / f"{key}_4kv2_s0_{sp}_outputs.jsonl", F / "B_repair/rescored" / f"{key}_4kv2_s0_{split}"
    if lang == "ro":
        if key.startswith("p-"):
            return F / "B3/gmtw" / f"base_{key}_{sp}_outputs.jsonl", F / "B3/rescored" / f"base_{key}_{split}"
        return F / "B_repair/gmtw" / f"base_{key}_{sp}_outputs.jsonl", F / "B_repair/rescored" / f"base_{key}_{split}"
    if key in B2TAG:
        n = f"{B2TAG[key]}_native_{split}_{lang}"
        return F / "B2/gmtw" / f"{n}_outputs.jsonl", F / "B2/rescored" / n
    n = f"{key}_native_{split}_{lang}"
    return F / "R1_xling/gmtw" / f"{n}_outputs.jsonl", F / "R1_xling/rescored" / n




def main():
    OUT.mkdir(parents=True, exist_ok=True)
    worlds = {}
    for split, fn in (("standard", "v0_DE_test.jsonl"), ("adversarial", "hard.jsonl")):
        for line in open(RS / "inputs" / fn, encoding="utf-8"):
            r = json.loads(line)
            worlds[(split, r["instance_id"])] = r
    frame = []
    conds = [("standard", "ro"), ("standard", "en"), ("standard", "de"), ("adversarial", "ro")]
    for split, lang in conds:
        runs = [(k, False) for k in NAMES] + ([(k, True) for k in ADAPTED8] if lang == "ro" else [])
        for key, rep in runs:
            g, d = gen_file(key, split, lang, rep)
            if not (d / "summary.json").exists() or not g.exists():
                print("missing", key, split, lang, rep)
                continue
            outs = {json.loads(l)["instance_id"]: json.loads(l)["output"] for l in open(g, encoding="utf-8")}
            for line in open(d / "per_instance.jsonl", encoding="utf-8"):
                r = json.loads(line)
                if not r["eligible"]:
                    continue
                frame.append({"split": split, "lang": lang, "key": key, "repaired": rep, "run": d.name,
                              "instance_id": r["instance_id"], "family": r["family"], "J": int(r["joint"]),
                              "S": int(r["schema"]), "T": r["T"], "R0": int(r["raw_ok"]), "QA": r.get("QA"),
                              "parse_stage": r["parse_stage"], "constraints": r["constraints"],
                              "output": outs[r["instance_id"]]})
    rng = random.Random(SEED)
    sample, cells = [], {}
    for split, lang in conds:
        for fam in ("travel", "schedule", "fact", "recipe"):
            for j in (0, 1):
                pool = [x for x in frame if (x["split"], x["lang"], x["family"], x["J"]) == (split, lang, fam, j)]
                rng.shuffle(pool)
                bykey = {}
                for x in pool:
                    bykey.setdefault(x["key"] + ("+rep" if x["repaired"] else ""), []).append(x)
                order = sorted(bykey)
                rng.shuffle(order)
                picked, used = [], set()
                while len(picked) < PER_CELL and any(bykey.values()):
                    for kk in order:
                        while bykey[kk] and bykey[kk][0]["instance_id"] in used:
                            bykey[kk].pop(0)
                        if bykey[kk] and len(picked) < PER_CELL:
                            x = bykey[kk].pop(0)
                            used.add(x["instance_id"])
                            picked.append(x)
                cells[f"{split}|{lang}|{fam}|J={j}"] = {"pool": len(pool), "sampled": len(picked)}
                sample += picked
    rng.shuffle(sample)
    sheet, key = [], []
    for n, x in enumerate(sample, 1):
        iid = f"H{n:03d}"
        w = worlds[(x["split"], x["instance_id"])]
        pr = w[f"prompt_{x['lang']}"]
        req = []
        for c in w["world"]["constraints"]:
            req.append((c["id"], c.get(f"description_{x['lang']}") or c.get("description_en") or c.get("description_ro")))
        for g in w["world"]["goals"]:
            req.append((g["id"], g.get("description")))
        row = {"item": iid, "language": x["lang"], "task_family": x["family"], "prompt": pr, "response": x["output"],
               "A_final_json_present_and_valid_as_written": "", "A_json_usable_after_minor_fixes": "",
               "A_required_keys_and_types_ok": ""}
        for i in range(MAXC):
            cid, txt = req[i] if i < len(req) else ("", "")
            row[f"req{i + 1}_id"] = cid
            row[f"req{i + 1}_text"] = txt
            row[f"A_req{i + 1}_satisfied"] = ""
        row["A_fact_answer_correct"] = "" if x["family"] == "fact" else "n/a"
        row["A_task_fully_solved"] = ""
        row["A_notes"] = ""
        sheet.append(row)
        key.append({"item": iid, "checkpoint": NAMES[x["key"]][0] + (" (repaired s0)" if x["repaired"] else ""),
                    "run": x["run"], "split": x["split"], "lang": x["lang"], "instance_id": x["instance_id"],
                    "family": x["family"], "eval_R0": x["R0"], "eval_S": x["S"], "eval_T": x["T"], "eval_J": x["J"],
                    "eval_QA": x["QA"], "eval_parse_stage": x["parse_stage"],
                    **{f"eval_req{i + 1}": "" for i in range(MAXC)}})
        verdict = {c["id"]: int(c["satisfied"]) for c in x["constraints"]}
        for i, (cid, _) in enumerate(req[:MAXC]):
            key[-1][f"eval_req{i + 1}"] = verdict.get(cid, "")
    for name, rows in (("annotation_sheet.csv", sheet), ("answer_key.csv", key)):
        with open(OUT / name, "w", newline="", encoding="utf-8-sig") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
            wr.writeheader()
            wr.writerows(rows)
    (OUT / "sample_manifest.json").write_text(json.dumps({"seed": SEED, "per_cell": PER_CELL, "n_items": len(sample),
                                                          "frame_size": len(frame), "cells": cells}, indent=1))
    print(len(frame), len(sample))




if __name__ == "__main__":
    main()



