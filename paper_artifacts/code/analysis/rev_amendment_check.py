#!/usr/bin/env python3
"""Apply amendment A1 (rev_eval_amendment.py) to every scored run used in the article (published_runs()).


1. German runs: rescore each with the amended runner into REV/rescored_amended/<group>/<run> (new directories).
2. Romanian and English runs: rescore in-process with and without A1 and require identical per-task results.
Writes REV/rescored_amended/amendment_check.json.
"""
import glob
import hashlib
import json
import pathlib
import subprocess
import sys


HERE = pathlib.Path(__file__).resolve().parent
F = HERE.parent
REPO = HERE.parents[2]
OUT = F / "REV/rescored_amended"
GROUPS = {"REV/archived_rescored": "archived", "B_repair/rescored": "B_repair", "B3/rescored": "B3",
          "R1_xling/rescored": "R1_xling", "B2/rescored": "B2", "B5/rescored": "B5"}
KEYS = ("T", "raw_ok", "normalized_ok", "recovered", "schema", "joint", "QA")
ADAPTED = ["rollama31-dpo", "rollama3-dpo", "romistral-dpo", "romistral-sft", "rogemma2-dpo", "rogemma2-sft",
           "rollama2-sft", "rogemma-dpo"]
PARENTS = ["p-llama31-it", "p-llama3-it", "p-gemma2-it", "p-gemma7-it"]




def published_runs():
    """The scored runs used in the article and published in paper_artifacts (also used by rev_export_github.py)."""
    dirs = sorted(glob.glob(str(F / "REV/archived_rescored/*")))
    dirs += [str(F / "B_repair/rescored" / f"base_{k}_{sp}") for k in ADAPTED for sp in ("standard", "adversarial")]
    dirs += [str(F / "B_repair/rescored" / f"{k}_4kv2_s{s}_{sp}") for k in ADAPTED for s in range(3)
             for sp in ("standard", "adversarial")]
    dirs += [str(F / "B3/rescored" / f"base_{p}_{sp}") for p in PARENTS for sp in ("standard", "adversarial")]
    dirs += sorted(glob.glob(str(F / "B2/rescored/*_native_*"))) + sorted(glob.glob(str(F / "R1_xling/rescored/*")))
    dirs += sorted(glob.glob(str(F / "B5/rescored/*")))
    return [pathlib.Path(d) for d in dirs if (pathlib.Path(d) / "summary.json").exists()]




def amended_dir(d):
    return OUT / GROUPS[str(d.parent.relative_to(F))] / d.name




def local_input(s):
    """The run's saved-output file in this clone (summary.json records an absolute path on the original machine)."""
    p = s["input_file"]
    i = max(p.find("/new_data/"), p.find("/results/followup/"))
    f = REPO / p[i + 1:]
    if hashlib.sha256(f.read_bytes()).hexdigest() != s["input_sha256"]:
        raise ValueError(f"input differs from the scored file: {f}")
    return f




def runs():
    for d in published_runs():
        yield str(d.parent.relative_to(F)), d, json.loads((d / "summary.json").read_text(encoding="utf-8"))




def main():
    sys.path.insert(0, str(HERE))
    import rev_eval_amendment as a1
    rso = a1.rso
    plain = {s: rso.load_cohort(s)[0] for s in ("standard", "adversarial")}
    amended = {s: a1.load_cohort_amended(s)[0] for s in ("standard", "adversarial")}
    report = {"amendment": a1.AMENDMENT, "german_rescored": [], "ro_en_checked": 0, "ro_en_changed": []}
    for g, d, s in runs():
        if d.name.endswith("_de"):
            dest = amended_dir(d)
            if not (dest / "summary.json").exists():
                subprocess.run([sys.executable, "-X", "utf8", str(HERE / "rev_eval_amendment.py"), "--split", s["split"],
                                "--outputs", str(local_input(s)), "--out-dir", str(dest), "--label", s["label"]],
                               check=True)
            new = json.loads((dest / "summary.json").read_text(encoding="utf-8"))
            assert new["input_sha256"] == s["input_sha256"], d
            report["german_rescored"].append({"run": f"{g}/{d.name}", "J_before": s["joint"]["mean"],
                                              "J_after": new["joint"]["mean"], "T_before": s["T"]["mean"],
                                              "T_after": new["T"]["mean"]})
            continue
        outs = {}
        for line in open(local_input(s), encoding="utf-8"):
            r = json.loads(line)
            outs[r[s.get("input_id_field", "instance_id")]] = r[s.get("input_output_field", "output")]
        old = {}
        for line in open(d / "per_instance.jsonl", encoding="utf-8"):
            r = json.loads(line)
            old[r["instance_id"]] = r
        changed = 0
        for i, r in old.items():
            a = rso.score(amended[s["split"]][i], outs[i])
            b = rso.score(plain[s["split"]][i], outs[i])
            if any(a[k] != b[k] for k in KEYS) or any(a[k] != r[k] for k in KEYS):
                changed += 1
        report["ro_en_checked"] += 1
        if changed:
            report["ro_en_changed"].append({"run": f"{g}/{d.name}", "tasks_changed": changed})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "amendment_check.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    print(f"German runs rescored: {len(report['german_rescored'])}; RO/EN runs checked: {report['ro_en_checked']}; "
          f"RO/EN runs changed: {len(report['ro_en_changed'])}")
    for r in report["german_rescored"]:
        print(f"  {r['run']:60s} J {100 * r['J_before']:5.1f} -> {100 * r['J_after']:5.1f}")
    for r in report["ro_en_changed"]:
        print("  CHANGED", r)




if __name__ == "__main__":
    main()



