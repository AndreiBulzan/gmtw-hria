#!/usr/bin/env python3
"""Amendment A1 to the frozen corrected GMTW evaluator: German displayed-name aliases.


The German standard prompts display four entity names that differ from the world's `name_de`, so the frozen
evaluator (repair_study/rescoring/code/rescore.py, unchanged) rejects a German answer that copies the prompt:


    world name_de (accepted)        name displayed in the German prompt (rejected before A1)
    Kundenbesprechung               Kundengespräch
    Projekttreffen                  Projektbesprechung
    Technische Werkstatt            Technischer Workshop
    Joghurt mit Obst und Müsli      Joghurt mit Früchten und Granola


A1 adds each displayed name as an extra alias of the entity that already carries the world name. No other rule
changes. Romanian and English prompts display only names the evaluator already accepts (see
test_rev_eval_amendment.py), and adding the aliases changes no Romanian or English score (rev_amendment_check.py).


Usage (same arguments as the unchanged runner; writes a new directory, never overwrites):
    python -X utf8 rev_eval_amendment.py --split standard --outputs X.jsonl --out-dir DIR [--label L]
"""
import hashlib
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
RS = HERE.parents[2] / "repair_study/rescoring"
sys.path.insert(0, str(RS / "code"))
import rescore_saved_outputs as rso  # noqa: E402


AMENDMENT = "A1-german-displayed-aliases"
DISPLAYED_ALIASES = {
    "Kundenbesprechung": "Kundengespräch",
    "Projekttreffen": "Projektbesprechung",
    "Technische Werkstatt": "Technischer Workshop",
    "Joghurt mit Obst und Müsli": "Joghurt mit Früchten und Granola",
}




def amend(instances):
    """Add the displayed German names as aliases, in place. Returns the number of aliases added."""
    added = 0
    for inst in instances.values():
        for ent in inst.world.canonical_entities.values():
            for world_name, shown in DISPLAYED_ALIASES.items():
                if world_name in ent.aliases and shown not in ent.aliases:
                    ent.aliases.append(shown)
                    added += 1
    return added




def load_cohort_amended(split, _orig=rso.load_cohort):
    instances, retained = _orig(split)
    amend(instances)
    return instances, retained




def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()




def main():
    rso.load_cohort = load_cohort_amended
    out_dir = pathlib.Path(sys.argv[sys.argv.index("--out-dir") + 1])
    rso.main()
    s = out_dir / "summary.json"
    if s.exists():
        summ = json.loads(s.read_text(encoding="utf-8"))
        summ["evaluator_amendment"] = {"id": AMENDMENT, "file": "results/followup/code/rev_eval_amendment.py",
                                       "sha256": sha256(__file__), "aliases": DISPLAYED_ALIASES}
        s.write_text(json.dumps(summ, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")




if __name__ == "__main__":
    main()



