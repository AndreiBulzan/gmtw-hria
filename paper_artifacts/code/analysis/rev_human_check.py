#!/usr/bin/env python3
"""Small independent human check of the evaluator (suggested by the reviewers; preliminary).


make   : draws one response per stratum of the existing 256-item sample (4 conditions x 4 task families x
         evaluator J verdict = 32 strata; seed 20261204), preferring responses that were NOT in the earlier
         adjudication file. Writes two identical blank sheets for two readers, who judge independently with the
         evaluator's and the AI annotation's labels hidden:
             revision/human_check/reader_1.md, reader_2.md, INSTRUCTIONS.md
         and the hidden selection REV/human_check/selection.json.
score  : parses both filled sheets and reports, per judgment type, the two readers' agreement (Cohen's kappa)
         and each reader's agreement with the evaluator (labels after amendment A1), listing every disagreement.
         Writes REV/human_check/human_check_{report.json,disagreements.csv}.


    python results/followup/code/rev_human_check.py make
    python results/followup/code/rev_human_check.py score
"""
from __future__ import annotations


import csv
import json
import pathlib
import random
import re
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rev_validation_hybrid import QTEXT, judgments, kappa, load_key, load_sheet  # noqa: E402


F = HERE.parent
REPO = HERE.parents[2]
HC = F / "REV/human_check"
SHEETS = REPO / "revision/human_check"
SEED = 20261204
ORDER = ["R0", "Rr", "S", "QA", "J"]




def make():
    sheet, key = load_sheet(), load_key()
    seen = {x["item"] for x in json.loads((F / "REV/validation_ai/adjudication_items.json").read_text(encoding="utf-8"))}
    cells = {}
    for item in sheet:
        k = key[item]
        cells.setdefault((k["split"], k["lang"], k["family"], k["eval_J"]), []).append(item)
    rng = random.Random(SEED)
    chosen, reused = [], []
    for cell in sorted(cells):
        fresh = sorted(i for i in cells[cell] if i not in seen)
        pick = rng.choice(fresh) if fresh else rng.choice(sorted(cells[cell]))
        if not fresh:
            reused.append(pick)
        chosen.append(pick)
    rng.shuffle(chosen)
    HC.mkdir(parents=True, exist_ok=True)
    (HC / "selection.json").write_text(json.dumps({"seed": SEED, "items": chosen, "strata": len(cells),
                                                   "reused_from_adjudication_file": reused}, indent=1))
    SHEETS.mkdir(parents=True, exist_ok=True)
    nq = 0
    body = []
    for n, item in enumerate(chosen, 1):
        r, k = sheet[item], key[item]
        qs = judgments(r, k)
        nq += len(qs)
        body += ["---", f"## {n}/{len(chosen)} | {item} | language: {r['language']} | task: {r['task_family']}", "",
                 "### Prompt", "`````text", r["prompt"], "`````", "", "### Response", "`````text", r["response"], "`````",
                 "", "### Questions"]
        for jk, text, _ in qs:
            body.append(f"- [{jk}] {text} → ")
        body += ["", "Note → ", ""]
    for reader in (1, 2):
        head = ["# Human check of the GMTW-Ro evaluator - reader " + str(reader), "",
                "Reader (initials) → ", "", "Languages you read without a translation tool → ", "",
                "Work ALONE: do not discuss items with the other reader, and do not use any AI assistant (Copilot,",
                "ChatGPT, ...) to answer. Type y, n or ? after every arrow; see INSTRUCTIONS.md.", ""]
        (SHEETS / f"reader_{reader}.md").write_text("\n".join(head + body) + "\n", encoding="utf-8")
    (SHEETS / "INSTRUCTIONS.md").write_text(INSTRUCTIONS.format(n=len(chosen), nq=nq), encoding="utf-8")
    print(f"{len(chosen)} responses, {nq} questions per reader; reused from the adjudication file: {reused}")




INSTRUCTIONS = """# Human check of the evaluator: instructions


Two readers, {n} model responses each ({nq} yes/no questions, about 1-1.5 hours). Each reader fills in their OWN
file, `reader_1.md` or `reader_2.md`, alone. The two files contain the same responses.


**Rules (they are what make this a valid human check):**
- Work independently: do not look at the other reader's file and do not discuss items until both are finished.
- Answer yourself. Do not ask Copilot, ChatGPT or any other AI to read or answer the items. A dictionary or
  DeepL for single words is fine; write in the header which languages you read without help.
- Do not open the score files, `answer_key.csv`, `annotations_AI-*.csv` or anything under `validation_ai/`.


**How to answer:** after every arrow type `y`, `n` or `?` (`?` only if undecidable; then say why on the `Note`
line). Judge only the LAST JSON object in the response, not the explanation. The guideline is
`results/followup/REV/human_validation/GUIDELINES.md`; the short version:
- R0: valid JSON exactly as written? Rr: valid after purely mechanical fixes (quotes, a missing brace)?
- S: exactly the keys the prompt's format asks for, with the right value types?
- requirements: is each listed requirement satisfied by the JSON?
- QA (factual items): is the answer correct for the question asked, using the prompt's context?
- J: is the JSON a complete, correct solution to what the prompt asks?
Entities may be named by ID, Romanian name or translation if unambiguous. Check numbers against the prompt.
If you cannot read a response's language at all, answer `?` for its questions and write `language` in the Note.


Do not edit headings, item IDs or the prompt/response blocks. When both files are done, say so and the scores
are computed with `python results/followup/code/rev_human_check.py score`.
"""




def parse(path):
    text = path.read_text(encoding="utf-8")
    who = re.search(r"^Reader \(initials\) → *(.*)$", text, re.M).group(1).strip()
    out, blank = {}, []
    for sec in text.split("\n---\n")[1:]:
        item = re.search(r"^## \d+/\d+ \| (H\d+) ", sec, re.M).group(1)
        body = re.sub(r"`````text\n.*?\n`````", "", sec, flags=re.S)
        for m in re.finditer(r"^- \[(\w+)\] .* → *(.*)$", body, re.M):
            a = m.group(2).strip().lower()
            if a not in ("y", "n", "?"):
                blank.append(f"{item}:{m.group(1)}")
            out[(item, m.group(1))] = {"y": 1, "n": 0}.get(a)
    if blank:
        sys.exit(f"{path.name}: {len(blank)} questions unanswered or not y/n/?, e.g. {blank[:5]}")
    return who, out




def score():
    import rev_validation_ai as va
    sel = json.loads((HC / "selection.json").read_text())["items"]
    sheet, key = load_sheet(), load_key()
    (w1, a1), (w2, a2) = parse(SHEETS / "reader_1.md"), parse(SHEETS / "reader_2.md")
    ev = {}
    for item in sel:
        lab = va.corrected(sheet[item], key[item])
        for jk, _, _ in judgments(sheet[item], key[item]):
            ev[(item, jk)] = lab[jk]
    group = lambda jk: "requirement" if jk.startswith("req") else jk
    rows, dis = {}, []
    for (item, jk), e in ev.items():
        x, y = a1.get((item, jk)), a2.get((item, jk))
        g = rows.setdefault(group(jk), {"rr": [], "e1": [], "e2": []})
        if x is not None and y is not None:
            g["rr"].append((x, y))
        if x is not None:
            g["e1"].append((x, e))
        if y is not None:
            g["e2"].append((y, e))
        if len({v for v in (x, y, e) if v is not None}) > 1 or None in (x, y):
            dis.append({"item": item, "judgment": jk, "reader_1": x, "reader_2": y, "evaluator": e})
    agree = lambda p: round(sum(a == b for a, b in p) / len(p), 3) if p else None
    report = {"readers": [w1, w2], "items": len(sel), "judgments": len(ev), "by_judgment": {
        g: {"n_both_readers": len(v["rr"]), "reader_agreement": agree(v["rr"]),
            "reader_kappa": round(kappa(v["rr"]), 3) if v["rr"] else None,
            "reader1_vs_evaluator": agree(v["e1"]), "reader2_vs_evaluator": agree(v["e2"]),
            "both_readers_agree_and_differ_from_evaluator": sum(
                1 for d in dis if group(d["judgment"]) == g and d["reader_1"] is not None
                and d["reader_1"] == d["reader_2"] != d["evaluator"])}
        for g, v in sorted(rows.items(), key=lambda kv: (ORDER + ["requirement"]).index(kv[0]))}}
    (HC / "human_check_report.json").write_text(json.dumps(report, indent=1))
    with open(HC / "human_check_disagreements.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["item", "judgment", "reader_1", "reader_2", "evaluator"])
        w.writeheader()
        w.writerows(dis)
    print(json.dumps(report, indent=1))




if __name__ == "__main__":
    {"make": make, "score": score}[sys.argv[1]]()



