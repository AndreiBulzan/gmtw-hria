"""B7 -- structural-family transfer: family split + rebuilt Track A (CPU).


Families = filters.dedupe.schema_fingerprint (types, constraint kinds, child structure;
names/values ignored) -- the existing structural fingerprint. A random 50% (seed 0) of the
800 families present among the 1,210 non-trivial eval schemas are HELD OUT. In
train_mix_4k_v2, every Track A record whose schema belongs to a held-out family is replaced by
an unused record of the same language from the generated pool (track_a.jsonl RO,
english_structured.jsonl EN) whose family is not held out. Tracks B and C, sizes, language
split and order are unchanged; the val file is reused unchanged (loss monitoring only).


Outputs: B7/corpus/train_mix_b7.jsonl, B7/family_split.json (held-out fingerprints; eval ids
in held-out vs seen families, for both the 1,210 and 706 subsets), B7/corpus/manifest.json.
"""
from __future__ import annotations


import collections
import hashlib
import json
import pathlib
import random
import sys


REPO = pathlib.Path(__file__).resolve().parents[3]
RS = REPO / "repair_study"
sys.path.insert(0, str(RS / "code/ro-so"))
from filters.dedupe import schema_fingerprint  # noqa: E402


OUT = REPO / "results/followup/B7"
SEED = 0




def fp(s):
    try:
        return schema_fingerprint(s)
    except Exception:
        return None




def main():
    (OUT / "corpus").mkdir(parents=True, exist_ok=False)
    ev = [json.loads(l) for l in open(RS / "eval/jsonschemabench/test_split.jsonl", encoding="utf-8")]
    triv = json.loads((RS / "eval/jsonschemabench/test_split_trivially_satisfiable.json").read_text())
    nontriv = [r for r in ev if not triv[r["id"]]]
    fams = sorted({fp(r["schema"]) for r in nontriv} - {None})
    rng = random.Random(SEED)
    rng.shuffle(fams)
    held = set(fams[:len(fams) // 2])


    mix = [json.loads(l) for l in open(RS / "corpus/train_mix_4k_v2.jsonl", encoding="utf-8")]
    in_mix = {r["id"] for r in mix}
    pool = {"ro": [json.loads(l) for l in open(RS / "corpus/track_a.jsonl", encoding="utf-8")],
            "en": [json.loads(l) for l in open(RS / "corpus/english_structured.jsonl", encoding="utf-8")]}
    avail = {lg: [r for r in p if r.get("track") == "A" and r["id"] not in in_mix
                  and fp(r["schema"]) not in held] for lg, p in pool.items()}
    for lg in avail:
        rng.shuffle(avail[lg])
    out, replaced = [], collections.Counter()
    for r in mix:
        if r["track"] == "A" and fp(r["schema"]) in held:
            lg = r["meta"]["language"]
            new = avail[lg].pop()
            out.append(new)
            replaced[lg] += 1
        else:
            out.append(r)
    assert not any(r["track"] == "A" and fp(r["schema"]) in held for r in out)
    f = OUT / "corpus/train_mix_b7.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")


    sub = json.loads((REPO / "results/followup/A2/A2_subset_ids.json").read_text())
    efp = {r["id"]: fp(r["schema"]) for r in ev}
    split = {"seed": SEED, "n_families_nontrivial": len(fams), "n_held_out_families": len(held),
             "held_out_fingerprints": sorted(held)}
    for name in ("nontrivial_1210", "strict_706"):
        ids = sub[name]
        split[f"{name}_heldout_ids"] = [i for i in ids if efp[i] in held]
        split[f"{name}_seen_ids"] = [i for i in ids if efp[i] not in held]
    (OUT / "family_split.json").write_text(json.dumps(split), encoding="utf-8")
    man = {"n": len(out), "replaced_track_a": dict(replaced),
           "tracks": dict(collections.Counter(r["track"] for r in out)),
           "track_a_langs": dict(collections.Counter(r["meta"].get("language") for r in out if r["track"] == "A")),
           "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
           **{k: len(v) for k, v in split.items() if k.endswith("_ids")}}
    (OUT / "corpus/manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(json.dumps(man, indent=1))




if __name__ == "__main__":
    main()



