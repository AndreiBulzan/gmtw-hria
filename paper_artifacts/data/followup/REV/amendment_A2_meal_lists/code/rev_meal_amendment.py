#!/usr/bin/env python3
"""Amendment A2 to the frozen corrected GMTW evaluator: a recipe dish must be listed for the meal it is served at.


Every recipe prompt asks for "one dish for breakfast, lunch, and dinner from the options below" and lists the
dishes under each meal; the world records the same lists (payload["available_dishes"]). The frozen evaluator's
dish check (G_VALID_DISHES, check_valid_entity_ids) only asks whether a dish exists in the world, so a plan that
serves a lunch dish at dinner passes (item H246 of the validation sample: "Paste cu sos de roșii" for day2_cina).


A2 keeps the inherited check and additionally requires, in recipe worlds only, that every dish placed under a
meal key (dayN_<meal>, meal names in any prompt language) is in that meal's list. Nothing else changes: the same
requirement ID, the same number of requirements per task, the same parser, resolver and schema rule. Travel,
schedule and factual worlds are untouched. A2 builds on A1 (German displayed-name aliases).


Usage, same arguments as the unchanged runner; writes a new directory, never overwrites:
    python -X utf8 rev_meal_amendment.py --split standard --outputs X.jsonl --out-dir DIR [--label L]
"""
import contextlib
import hashlib
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
FCODE = HERE.parents[2] / "code"  # results/followup/code
sys.path.insert(0, str(FCODE))
import rev_eval_amendment as a1  # noqa: E402  (also puts the frozen evaluator on sys.path)
import rescore  # noqa: E402


rso = a1.rso
AMENDMENT = "A2-recipe-dish-listed-for-its-meal"
CHECK_FN = "check_valid_entity_ids"
_INHERITED = rescore.FUNCTIONS[CHECK_FN]




def meal_violations(world, plan):
    """[(key, dish_id, meals listing the dish)] for each dish served at a meal whose list does not contain it.


    `plan` is the evaluator's canonical plan (rescore.canonical_plan). Keys whose meal part is not one of the
    world's meals, empty slots, "null" and unresolved names are left to the schema, meals-filled and inherited
    dish checks, which already fail them where appropriate.
    """
    if world.world_type != "recipe" or not isinstance(plan, dict):
        return []
    lists = world.payload["available_dishes"]
    out = []
    for key, value in plan.items():
        if not isinstance(key, str) or "_" not in key or not isinstance(value, str) or not value or value == "null":
            continue
        meal = rescore.alias(key.split("_", 1)[1], rescore.MEAL_GROUPS)
        if meal not in lists:
            continue
        eid = rescore.inherited._resolve_entity_id(world, value)
        if eid in world.canonical_entities and eid not in lists[meal]:
            out.append((key, eid, "|".join(m for m, ids in lists.items() if eid in ids)))
    return out




def check_valid_dishes_for_meal(world, plan, params):
    """The inherited existence check and, for recipe worlds, the meal-list check."""
    return bool(_INHERITED(world, plan, params)) and not meal_violations(world, plan)




@contextlib.contextmanager
def amended():
    """Score with A2 inside the block (the frozen module is restored afterwards)."""
    rescore.FUNCTIONS[CHECK_FN] = check_valid_dishes_for_meal
    try:
        yield
    finally:
        rescore.FUNCTIONS[CHECK_FN] = _INHERITED




def plan_violations(instance, output):
    """Meal-list violations of the object the evaluator selects from one saved response."""
    w = instance.world
    plan, collision = rescore.canonical_plan(w, rescore.parse(output)["plan"])
    if not plan or collision or not rescore.correct_value_types(w, plan):
        return []  # the evaluator already fails every requirement of such a plan
    return meal_violations(w, plan)




def correct_record(record):
    """A stored per-task record with A2 applied, for a record whose dish check A2 fails."""
    r = json.loads(json.dumps(record))
    for c in r["constraints"]:
        if c["check_fn"] == CHECK_FN:
            c["satisfied"] = False
    sat = [c["satisfied"] for c in r["constraints"]]
    r["T"] = sum(sat) / len(sat)
    r["joint"] = bool(r["schema"]) and all(sat)
    return r




def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()




def main():
    rso.load_cohort = a1.load_cohort_amended
    out_dir = pathlib.Path(sys.argv[sys.argv.index("--out-dir") + 1])
    with amended():
        rso.main()
    s = out_dir / "summary.json"
    if s.exists():
        summ = json.loads(s.read_text(encoding="utf-8"))
        summ["evaluator_amendment"] = [
            {"id": a1.AMENDMENT, "file": "results/followup/code/rev_eval_amendment.py", "sha256": sha256(a1.__file__),
             "aliases": a1.DISPLAYED_ALIASES},
            {"id": AMENDMENT, "file": "results/followup/REV/amendment_A2_meal_lists/code/rev_meal_amendment.py",
             "sha256": sha256(__file__)}]
        s.write_text(json.dumps(summ, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")




if __name__ == "__main__":
    main()



