"""REV -- agreement between human annotations and the corrected evaluator (Reviewer 2, item 2).


Usage: rev_human_agreement.py annotations_A.csv [annotations_B.csv]


For each judgment (R0 <- valid as written, Rr <- usable after minor fixes, S <- keys and types,
per-requirement, QA <- fact answer correct, J <- task fully solved) reports, against the evaluator's
hidden verdicts in answer_key.csv: n, raw agreement, Cohen's kappa, evaluator false-positive rate
(evaluator 1, human 0, over human 0) and false-negative rate (evaluator 0, human 1, over human 1), with
95% percentile bootstrap intervals over items (5,000 resamples, seed 42). With two sheets, also the
inter-annotator kappa and the evaluator's agreement with the items where the annotators agree.
'?' and blank answers are excluded per judgment. Writes agreement_report.csv and disagreements.csv
next to the first sheet.
"""
from __future__ import annotations


import csv
import pathlib
import random
import sys


MAP = {"y": 1, "yes": 1, "da": 1, "1": 1, "n": 0, "no": 0, "nu": 0, "0": 0}




def read(p):
    with open(p, encoding="utf-8-sig") as fh:
        return {r["item"]: r for r in csv.DictReader(fh)}




def kappa(pairs):
    n = len(pairs)
    if n == 0:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    pa = sum(a for a, _ in pairs) / n
    pb = sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0




def rates(pairs):
    """pairs = (human, evaluator)."""
    h0 = [e for h, e in pairs if h == 0]
    h1 = [e for h, e in pairs if h == 1]
    fpr = sum(h0) / len(h0) if h0 else float("nan")
    fnr = sum(1 - e for e in h1) / len(h1) if h1 else float("nan")
    return fpr, fnr




def boot(pairs, fn, n=5000, seed=42):
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        s = rng.choices(pairs, k=len(pairs))
        v = fn(s)
        if v == v:
            vals.append(v)
    vals.sort()
    if not vals:
        return float("nan"), float("nan")
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]




def judgments(ann, key):
    """yield (item, judgment name, human, evaluator)."""
    for item, a in ann.items():
        k = key[item]
        spec = [("R0", "A_final_json_present_and_valid_as_written", "eval_R0"),
                ("Rr_or_R0", "A_json_usable_after_minor_fixes", None),
                ("S", "A_required_keys_and_types_ok", "eval_S"),
                ("J", "A_task_fully_solved", "eval_J")]
        if k["family"] == "fact":
            spec.append(("QA", "A_fact_answer_correct", "eval_QA"))
        for name, col, ecol in spec:
            h = MAP.get(a.get(col, "").strip().lower())
            if h is None or ecol is None:
                continue
            ev = k[ecol]
            ev = 1 if ev in ("1", "True", "true") else 0 if ev in ("0", "False", "false") else None
            if ev is not None:
                yield item, name, h, ev
        for i in range(1, 11):
            h = MAP.get(a.get(f"A_req{i}_satisfied", "").strip().lower())
            ev = k.get(f"eval_req{i}", "")
            if h is None or ev == "":
                continue
            yield item, "requirement", h, int(ev)




def main():
    sheets = [pathlib.Path(p) for p in sys.argv[1:]]
    out = sheets[0].parent
    key = read(out / "answer_key.csv")
    anns = [read(p) for p in sheets]
    report, dis = [], []
    for si, ann in enumerate(anns):
        by = {}
        for item, name, h, e in judgments(ann, key):
            by.setdefault(name, []).append((h, e, item))
        for name, rows in sorted(by.items()):
            pairs = [(h, e) for h, e, _ in rows]
            agree = sum(h == e for h, e in pairs) / len(pairs)
            k = kappa(pairs)
            fpr, fnr = rates(pairs)
            report.append({"annotator": sheets[si].stem, "judgment": name, "n": len(pairs),
                           "agreement": round(agree, 3),
                           "agreement_ci": "[%.3f, %.3f]" % boot(pairs, lambda s: sum(a == b for a, b in s) / len(s)),
                           "kappa": round(k, 3), "kappa_ci": "[%.3f, %.3f]" % boot(pairs, kappa),
                           "evaluator_FPR": round(fpr, 3), "evaluator_FNR": round(fnr, 3),
                           "human_positive_rate": round(sum(h for h, _ in pairs) / len(pairs), 3)})
            for h, e, item in rows:
                if h != e:
                    dis.append({"annotator": sheets[si].stem, "item": item, "judgment": name, "human": h,
                                "evaluator": e, "checkpoint": key[item]["checkpoint"], "family": key[item]["family"],
                                "lang": key[item]["lang"], "notes": ann[item].get("A_notes", "")})
    if len(anns) == 2:
        a, b = anns
        for col, name in (("A_task_fully_solved", "J"), ("A_required_keys_and_types_ok", "S"),
                          ("A_final_json_present_and_valid_as_written", "R0"), ("A_fact_answer_correct", "QA")):
            pairs = []
            for item in set(a) & set(b):
                x, y = MAP.get(a[item].get(col, "").strip().lower()), MAP.get(b[item].get(col, "").strip().lower())
                if x is not None and y is not None:
                    pairs.append((x, y))
            if pairs:
                report.append({"annotator": "inter-annotator", "judgment": name, "n": len(pairs),
                               "agreement": round(sum(x == y for x, y in pairs) / len(pairs), 3),
                               "kappa": round(kappa(pairs), 3), "kappa_ci": "[%.3f, %.3f]" % boot(pairs, kappa)})
    for name, rows in (("agreement_report.csv", report), ("disagreements.csv", dis)):
        if rows:
            cols = list(dict.fromkeys(c for r in rows for c in r))
            with open(out / name, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=cols)
                w.writeheader()
                w.writerows(rows)
    for r in report:
        print(r)




if __name__ == "__main__":
    main()


	
