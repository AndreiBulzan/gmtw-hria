"""B5 step 1 (evaluator env): per-instance JSON schema for schema-guided decoding.


Structure only, taken from the corrected evaluator itself (rescore.expected_keys and
correct_value_types): the exact required key set, value types (travel: array of strings;
fact: string; recipe/schedule: string or null), no extra keys. NO enums: which entities
are chosen stays free, so T is still a test of the model, not of the grammar.


  <gmtw_rescore python> b5_build_schemas.py  -> results/followup/B5/schemas_{standard,adversarial}.json
"""
import json
import pathlib
import sys


REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "repair_study/rescoring/code"))
from rescore import expected_keys  # noqa: E402
from rescore_saved_outputs import load_cohort  # noqa: E402


OUT = REPO / "results/followup/B5"
OUT.mkdir(parents=True, exist_ok=True)
for split in ("standard", "adversarial"):
    instances = load_cohort(split)[0]
    schemas = {}
    for iid, inst in instances.items():
        wt = inst.world.world_type
        if wt == "travel":
            vt = {"type": "array", "items": {"type": "string"}}
        elif wt == "fact":
            vt = {"type": "string"}
        else:
            vt = {"type": ["string", "null"]}
        keys = sorted(expected_keys(inst.world))
        schemas[iid] = {"type": "object", "properties": {k: vt for k in keys},
                        "required": keys, "additionalProperties": False}
    (OUT / f"schemas_{split}.json").write_text(json.dumps(schemas, ensure_ascii=False), encoding="utf-8")
    print(split, len(schemas))



