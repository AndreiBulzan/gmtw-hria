"""REV -- feasibility witnesses for the retained GMTW-Ro worlds (Reviewer 1 comment 5, Reviewer 2 item 3).


For every retained world (438 standard + 240 adversarial) we search for a plan that the UNMODIFIED corrected
evaluator scores as schema-conforming with every task check passing (S = 1 and T = 1, hence J = 1). The
inherited check functions are only used to propose candidates; a witness counts only after
`rescore.score(instance, json.dumps(plan))` returns joint = True.


Search spaces (exhaustive unless the cap is reached):
  fact      {"answer": <the world's expected answer>}.
  travel    every assignment of each attraction to one day or to no day ((d+1)^n plans); if none passes and
            the world has no no-duplicates check, every choice of a non-empty attraction subset per day.
  schedule  every subset of appointments (subsets containing all high-priority appointments first, smaller
            first) x every injective placement of the subset into the day_slot keys; other keys null.
  recipe    each meal slot draws from the world's available dishes for that meal; single-day menus are
            screened by evaluating a plan that repeats that menu on every day (all inherited recipe checks
            except no-duplicates are per day or per dish); days are then combined depth-first with distinct
            dishes when the world forbids duplicates.
Result per world: witness (plan) / exhausted-without-witness / cap reached. Also records whether any
stored model output (archived, controlled-pipeline base, repaired seeds, constrained decoding) already
achieves J = 1 on that world ("empirical witness").


Writes REV/feasibility/witnesses_<split>.jsonl and REV/feasibility/summary.json.
"""
from __future__ import annotations


import csv
import glob
import itertools
import json
import multiprocessing as mp
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
F = HERE.parent
REPO = HERE.parents[2]
RS = REPO / "repair_study/rescoring"
sys.path.insert(0, str(RS / "code"))
from rescore import DAY_GROUPS, FUNCTIONS, SLOT_GROUPS, Instance, alias, canonical_plan, checks, expected_keys, score  # noqa: E402


OUT = F / "REV/feasibility"
CAP = 3_000_000
WORLD = {"standard": "v0_DE_test.jsonl", "adversarial": "hard.jsonl"}




def passes(inst, plan):
    """Fast proposal filter on the canonical plan, then the real scorer."""
    w = inst.world
    cp, coll = canonical_plan(w, plan)
    if coll:
        return False
    for c in checks(w):
        try:
            if not FUNCTIONS[c.check_fn](w, cp, c.params):
                return False
        except (TypeError, ValueError, AttributeError, KeyError, IndexError):
            return False
    return True




def verified(inst, plan):
    s = score(inst, json.dumps(plan, ensure_ascii=False))
    return bool(s["joint"]) and s["T"] == 1.0 and bool(s["schema"])




def solve_fact(inst):
    q = inst.world.payload["question"]
    plan = {"answer": q["expected_answer"]}
    return ("witness", plan, 1) if verified(inst, plan) else ("exhausted", None, 1)




def solve_travel(inst):
    w = inst.world
    p = w.payload
    d, ids = p["num_days"], [a["id"] for a in p["attractions"]]
    names = {a["id"]: a["name"] for a in p["attractions"]}
    n_eval = 0
    for assign in itertools.product(range(d + 1), repeat=len(ids)):
        plan = {f"day{k}": [names[i] for i, a in zip(ids, assign) if a == k] for k in range(1, d + 1)}
        n_eval += 1
        if passes(inst, plan) and verified(inst, plan):
            return "witness", plan, n_eval
    if any(c.check_fn == "check_no_duplicates" for c in checks(w)):
        return "exhausted", None, n_eval
    subsets = [s for r in range(1, len(ids) + 1) for s in itertools.combinations(ids, r)]
    for combo in itertools.product(subsets, repeat=d):
        n_eval += 1
        if n_eval > CAP:
            return "cap", None, n_eval
        plan = {f"day{k + 1}": [names[i] for i in combo[k]] for k in range(d)}
        if passes(inst, plan) and verified(inst, plan):
            return "witness", plan, n_eval
    return "exhausted", None, n_eval




def solve_schedule(inst):
    w = inst.world
    p = w.payload
    days = next(p[k] for k in ["days_ro", "days_en", "days_de", "days"] if p.get(k))
    slots = next(p[k] for k in ["slots_ro", "slots_en", "slots_de", "slots"] if p.get(k))
    keys = [alias(dd, DAY_GROUPS) + "_" + alias(ss, SLOT_GROUPS) for dd in days for ss in slots]
    assert set(keys) == expected_keys(w), (keys, expected_keys(w))
    appts = p["appointments"]
    high = [a["id"] for a in appts if a["priority"] == "high"]
    names = {a["id"]: a.get("name_ro") or a["name"] for a in appts}
    ids = [a["id"] for a in appts]
    subs = [s for r in range(0, len(ids) + 1) for s in itertools.combinations(ids, r)]
    subs.sort(key=lambda s: (not set(high) <= set(s), len(s)))
    n_eval = 0
    for s in subs:
        for place in itertools.permutations(keys, len(s)):
            n_eval += 1
            if n_eval > CAP:
                return "cap", None, n_eval
            plan = {k: None for k in keys}
            for a, k in zip(s, place):
                plan[k] = names[a]
            if passes(inst, plan) and verified(inst, plan):
                return "witness", plan, n_eval
    return "exhausted", None, n_eval




def solve_recipe(inst):
    w = inst.world
    p = w.payload
    meals = p.get("meals_per_day", ["mic_dejun", "pranz", "cina"])
    nd = p["num_days"]
    names = {x["id"]: x["name"] for x in p["dishes"]}
    opts = [p["available_dishes"][m] for m in meals]
    nodup = any(c.check_fn == "check_no_duplicates" for c in checks(w))
    n_eval = 0
    good = []
    for combo in itertools.product(*opts):
        if nodup and len(set(combo)) < len(combo):
            continue
        n_eval += 1
        rep = {f"day{k}_{m}": names[c] for k in range(1, nd + 1) for m, c in zip(meals, combo)}
        ok = True
        cp, _ = canonical_plan(w, rep)
        for c in checks(w):
            if c.check_fn == "check_no_duplicates":
                continue
            try:
                if not FUNCTIONS[c.check_fn](w, cp, c.params):
                    ok = False
                    break
            except (TypeError, ValueError, AttributeError, KeyError, IndexError):
                ok = False
                break
        if ok:
            good.append(combo)


    def dfs(chosen, used):
        nonlocal n_eval
        if len(chosen) == nd:
            plan = {f"day{k + 1}_{m}": names[c] for k, cb in enumerate(chosen) for m, c in zip(meals, cb)}
            n_eval += 1
            return plan if verified(inst, plan) else None
        for cb in good:
            if nodup and used & set(cb):
                continue
            r = dfs(chosen + [cb], used | set(cb))
            if r:
                return r
            if n_eval > CAP:
                return None
        return None


    plan = dfs([], set())
    if plan:
        return "witness", plan, n_eval
    return ("cap" if n_eval > CAP else "exhausted"), None, n_eval




SOLVERS = {"fact": solve_fact, "travel": solve_travel, "schedule": solve_schedule, "recipe": solve_recipe}




def work(args):
    split, raw = args
    inst = Instance.from_dict(raw)
    status, plan, n = SOLVERS[inst.world.world_type](inst)
    return {"split": split, "instance_id": raw["instance_id"], "family": inst.world.world_type,
            "status": status, "n_candidates": n, "witness": plan}




def empirical():
    """Worlds on which at least one stored model output scored J = 1, per split."""
    hits = {"standard": set(), "adversarial": set()}
    # the runs published with the article (paper_artifacts/data/scores.tar.gz)
    pats = ["REV/archived_rescored/*", "B_repair/rescored/base_*", "B_repair/rescored/*_4kv2_s*", "B2/rescored/*_native_*",
            "B3/rescored/base_p-llama31-it_*", "B3/rescored/base_p-llama3-it_*", "B3/rescored/base_p-gemma2-it_*",
            "B3/rescored/base_p-gemma7-it_*", "B5/rescored/*", "R1_xling/rescored/*"]
    from rev_stats import resolve_dir  # German runs: amendment-A1 rescoring
    n_runs = 0
    for pat in pats:
        for d in glob.glob(str(F / pat)):
            if not (pathlib.Path(d) / "summary.json").exists():
                continue
            d = resolve_dir(d)
            s = d / "summary.json"
            split = json.load(open(s))["split"]
            n_runs += 1
            for line in open(pathlib.Path(d) / "per_instance.jsonl", encoding="utf-8"):
                r = json.loads(line)
                if r["eligible"] and r["joint"]:
                    hits[split].add(r["instance_id"])
    return hits, n_runs




def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for split, fn in WORLD.items():
        keep = set((RS / "cohorts" / f"{split}_retained_ids.txt").read_text().split())
        for line in open(RS / "inputs" / fn, encoding="utf-8"):
            r = json.loads(line)
            if r["instance_id"] in keep:
                jobs.append((split, r))
    with mp.Pool(16) as pool:
        res = pool.map(work, jobs, chunksize=1)
    hits, n_runs = empirical()
    summ = {"cap_per_world": CAP, "empirical_runs_scanned": n_runs}
    for split in WORLD:
        rs = [r for r in res if r["split"] == split]
        for r in rs:
            r["empirical_J1"] = r["instance_id"] in hits[split]
        with open(OUT / f"witnesses_{split}.jsonl", "w", encoding="utf-8") as fh:
            for r in rs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        fam = {}
        for r in rs:
            f = fam.setdefault(r["family"], {"n": 0, "witness": 0, "exhausted": 0, "cap": 0, "empirical_J1": 0})
            f["n"] += 1
            f[r["status"]] += 1
            f["empirical_J1"] += r["empirical_J1"]
        summ[split] = {"n": len(rs), "witness": sum(r["status"] == "witness" for r in rs),
                       "exhausted_no_witness": [r["instance_id"] for r in rs if r["status"] == "exhausted"],
                       "cap_reached": [r["instance_id"] for r in rs if r["status"] == "cap"],
                       "empirical_J1": sum(r["empirical_J1"] for r in rs), "by_family": fam}
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False))
    # sanity check: the same search must find no witness for the worlds the audit excluded as infeasible
    ex = [r for r in csv.DictReader(open(RS / "cohorts/cohort_exclusions.csv", encoding="utf-8"))
          if "incompatible" in r["exclusion_reasons"].lower() or "infeas" in r["exclusion_reasons"].lower()]
    raws = {json.loads(l)["instance_id"]: json.loads(l) for l in open(RS / "inputs" / WORLD["standard"], encoding="utf-8")}
    chk = [work(("standard", raws[r["instance_id"]])) for r in ex]
    (OUT / "excluded_infeasible_check.json").write_text(json.dumps(chk, indent=1, ensure_ascii=False))
    print(json.dumps(summ, indent=1, ensure_ascii=False))




def refresh_empirical():
    """Recompute only the stored-response counts (empirical_J1) without repeating the witness search."""
    hits, n_runs = empirical()
    summ = json.loads((OUT / "summary.json").read_text())
    summ["empirical_runs_scanned"] = n_runs
    for split in WORLD:
        p = OUT / f"witnesses_{split}.jsonl"
        rs = [json.loads(l) for l in open(p, encoding="utf-8")]
        for r in rs:
            r["empirical_J1"] = r["instance_id"] in hits[split]
        with open(p, "w", encoding="utf-8") as fh:
            for r in rs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        summ[split]["empirical_J1"] = sum(r["empirical_J1"] for r in rs)
        for fam, f in summ[split]["by_family"].items():
            f["empirical_J1"] = sum(r["empirical_J1"] for r in rs if r["family"] == fam)
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False))
    print({k: summ[k]["empirical_J1"] for k in WORLD}, n_runs)




if __name__ == "__main__":
    refresh_empirical() if sys.argv[1:] == ["--empirical-only"] else main()



