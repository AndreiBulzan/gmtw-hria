#!/usr/bin/env python3
"""Apply amendment A2 (rev_meal_amendment.py) to every scored run used in the article and list what changes.


For each of the 160 published runs (rev_amendment_check.published_runs(); German runs as rescored under A1) and
each stored recipe record:
  1. re-select the evaluator's object from the saved response and check that the frozen evaluator (with A1)
     reproduces the stored record exactly (guards against reading the wrong response);
  2. score it again with A2 and require the result to equal the stored record with only the dish check failed
     (rev_meal_amendment.correct_record) when A2 finds a dish outside its meal's list, and the stored record
     otherwise.
Non-recipe records cannot change (A2 only acts in recipe worlds), so they are not re-read.


Writes, in this folder: meal_corrections.csv (one row per changed task and run) and meal_check.json (per-run and
per-group counts). No existing file is modified.
"""
import collections
import csv
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent
sys.path.insert(0, str(HERE))
import rev_meal_amendment as a2  # noqa: E402
import rev_amendment_check as chk  # noqa: E402  (results/followup/code, on sys.path via a2)
import rev_stats as rs  # noqa: E402


KEYS = ("T", "raw_ok", "normalized_ok", "recovered", "schema", "joint", "QA", "parse_stage", "constraints")
GROUP_LABEL = {"REV/archived_rescored": "archived", "B_repair/rescored:base": "repair study, base",
               "B_repair/rescored:repaired": "repair study, repaired seeds", "B3/rescored": "parents",
               "B2/rescored": "Llama-3.1/Gemma-2 pairs (EN/DE/RO)", "R1_xling/rescored": "EN/DE runs",
               "B5/rescored": "constrained decoding"}




def group_of(g, d):
    if g == "B_repair/rescored":
        return g + (":base" if d.name.startswith("base_") else ":repaired")
    return g




def same(a, b):
    return all(a[k] == b[k] for k in KEYS)




def main():
    cohort = {s: a2.a1.load_cohort_amended(s)[0] for s in ("standard", "adversarial")}
    rows, runs = [], []
    for g, d, s in chk.runs():
        split, lang = s["split"], rs.lang_of(d)
        stored_dir = rs.resolve_dir(d)
        outs = {}
        for line in open(chk.local_input(s), encoding="utf-8"):
            r = json.loads(line)
            outs[r[s.get("input_id_field", "instance_id")]] = r[s.get("input_output_field", "output")]
        n_rec = n_rec_j1 = n_changed = n_changed_j1 = 0
        j_before, j_after = [], []
        for line in open(stored_dir / "per_instance.jsonl", encoding="utf-8"):
            r = json.loads(line)
            if r["eligible"]:
                j_before.append(float(r["joint"]))
            if r["family"] != "recipe":
                if r["eligible"]:
                    j_after.append(float(r["joint"]))
                continue
            inst, out = cohort[split][r["instance_id"]], outs[r["instance_id"]]
            if not same(a2.rso.score(inst, out), r):
                raise ValueError(f"stored record not reproduced: {d} {r['instance_id']}")
            with a2.amended():
                new = a2.rso.score(inst, out)
            viol = a2.plan_violations(inst, out)
            dish_ok = next(c["satisfied"] for c in r["constraints"] if c["check_fn"] == a2.CHECK_FN)
            fix = bool(viol) and dish_ok
            if not same(new, a2.correct_record(r) if fix else r):
                raise ValueError(f"A2 runner and correction differ: {d} {r['instance_id']}")
            if r["eligible"]:
                n_rec += 1
                n_rec_j1 += bool(r["joint"])
                n_changed += fix
                n_changed_j1 += fix and bool(r["joint"])
                j_after.append(float(new["joint"]))
            if fix:
                w = inst.world
                rows.append({"group": g, "run": d.name, "split": split, "lang": lang, "instance_id": r["instance_id"],
                             "eligible": r["eligible"], "joint_before": r["joint"], "joint_after": new["joint"],
                             "T_before": round(r["T"], 6), "T_after": round(new["T"], 6),
                             "violations": "; ".join(f"{k}={w.canonical_entities[e].name} [listed under {m}]"
                                                     for k, e, m in viol)})
        runs.append({"group": group_of(g, d), "run": f"{g}/{d.name}", "split": split, "lang": lang,
                     "recipe_eligible": n_rec, "recipe_J1_before": n_rec_j1, "changed": n_changed,
                     "changed_J1": n_changed_j1, "J_before": sum(j_before) / len(j_before),
                     "J_after": sum(j_after) / len(j_after)})
        print(f"{g}/{d.name:45s} recipe J=1 {n_rec_j1:3d} -> {n_rec_j1 - n_changed_j1:3d}  "
              f"J {100 * runs[-1]['J_before']:5.1f} -> {100 * runs[-1]['J_after']:5.1f}")
    with open(OUT / "meal_corrections.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    groups = collections.OrderedDict()
    for r in runs:
        x = groups.setdefault(r["group"], {"label": GROUP_LABEL[r["group"]], "runs": 0, "recipe_J1_before": 0,
                                           "changed_J1": 0, "changed_any": 0, "dJ_pts": []})
        x["runs"] += 1
        x["recipe_J1_before"] += r["recipe_J1_before"]
        x["changed_J1"] += r["changed_J1"]
        x["changed_any"] += r["changed"]
        x["dJ_pts"].append(100 * (r["J_after"] - r["J_before"]))
    for x in groups.values():
        d = sorted(x.pop("dJ_pts"))
        x["dJ_pts_median"] = round(d[len(d) // 2] if len(d) % 2 else (d[len(d) // 2 - 1] + d[len(d) // 2]) / 2, 2)
        x["dJ_pts_min"] = round(d[0], 2)
    report = {"amendment": a2.AMENDMENT, "runs_checked": len(runs),
              "stored_recipe_records_reproduced": "all (else the script stops)",
              "changed_records_eligible": sum(r["changed"] for r in runs),
              "changed_records_listed": len(rows), "by_group": groups, "runs": runs}
    (OUT / "meal_check.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "runs"}, indent=1, ensure_ascii=False))




if __name__ == "__main__":
    main()



