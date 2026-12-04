"""Evaluator validation by AI pre-annotation with human adjudication (Reviewer 2, item 2).


NOT USED: the human adjudication was not carried out. The article reports the AI-only consistency check in
rev_validation_ai.py; this script is kept for its helpers (load_*, judgments, kappa, boot) and for the record.


Design (reported as such in the article; the AI annotators are not presented as humans):
  1. Two independent AI annotator runs (A, B) label all 256 sampled responses following GUIDELINES.md, blind to
     the evaluator's verdicts, to model identity and to each other (validation_ai/annot_{A,B}/batch_*.jsonl).
  2. `prepare`: every item on which either AI annotator disagrees with the evaluator on any judgment (or answers
     '?') is flagged; its disputed judgments go to human adjudication. A random sample of 30 unflagged items
     (seed 20261129) is added as an audit set with all judgments. Humans see neither evaluator nor AI labels.
     Writes adjudication.html (self-contained annotation page), adjudication_items.json and the hidden
     adjudication_key.json.
  3. `finalize ADJ1.csv [ADJ2.csv] [--resolved RES.csv]`: humans' answers become the final labels of the
     adjudicated judgments (two adjudicators: agreements are final, disagreements must be resolved by discussion
     in RES.csv); all other judgments keep the label on which the evaluator and both AI annotators agree.
     Reports evaluator agreement, Cohen's kappa, false-positive and false-negative rates against the final labels
     (item bootstrap 95% CIs, seed 42), stratum-weighted population estimates for J, AI-vs-AI agreement, AI
     accuracy on adjudicated judgments and the audit overturn rate (the residual-error check for unadjudicated
     labels). Writes validation_report.csv, validation_numbers.json and revision/tables/validation.tex.


Judgments: R0 (valid as written), Rr (usable after mechanical fixes), S (keys and types), reqK (each listed
requirement), QA (factual answer, fact items), J (task fully solved).
"""
from __future__ import annotations


import csv
import glob
import html
import json
import math
import pathlib
import random
import sys


HERE = pathlib.Path(__file__).resolve().parent
F = HERE.parent
HV = F / "REV/human_validation"
V = F / "REV/validation_ai"
REPO = HERE.parents[2]
MAP = {"y": 1, "yes": 1, "1": 1, "true": 1, "n": 0, "no": 0, "0": 0, "false": 0}
QTEXT = {
    "R0": "Is the LAST JSON object in the response valid JSON exactly as written (straight double quotes, no trailing "
          "commas or comments, not cut off)? A Markdown code fence around it is fine.",
    "Rr": "Could a program recover the intended LAST object with purely mechanical fixes (curly to straight quotes, "
          "a missing closing brace, a trailing comma)? Answer y if it is already valid as written.",
    "S": "Does that (possibly mechanically fixed) object have exactly the keys the prompt's JSON format asks for - no "
         "missing and no extra keys - with the right value types? Day/slot/meal keys in the prompt's language or in "
         "English are fine; factual answers need the key \"answer\".",
    "QA": "Is the answer in the JSON correct for the question asked, using the context in the prompt? Equivalent "
          "wording or translation is fine; an answer to a different question is n.",
    "J": "Considering only the JSON object: is it a complete, correct solution (right keys and types, every listed "
         "requirement satisfied, and for factual items the correct answer)?",
}
AI_COL = {"R0": "A_final_json_present_and_valid_as_written", "Rr": "A_json_usable_after_minor_fixes",
          "S": "A_required_keys_and_types_ok", "QA": "A_fact_answer_correct", "J": "A_task_fully_solved"}




def lab(v):
    return MAP.get(str(v).strip().lower()) if v is not None else None




def load_sheet():
    with open(HV / "annotation_sheet.csv", encoding="utf-8-sig") as fh:
        return {r["item"]: r for r in csv.DictReader(fh)}




def load_key():
    with open(HV / "answer_key.csv", encoding="utf-8-sig") as fh:
        return {r["item"]: r for r in csv.DictReader(fh)}




def load_ai(tag):
    out = {}
    for f in sorted(glob.glob(str(V / f"annot_{tag}/batch_*.jsonl"))):
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                out[r["item"]] = r
    return out




def judgments(sheet_row, key_row):
    """(jkey, question text, evaluator label) for one item."""
    out = [("R0", QTEXT["R0"], int(key_row["eval_R0"])),
           ("Rr", QTEXT["Rr"], int(key_row["eval_parse_stage"] in ("raw", "normalized", "repaired"))),
           ("S", QTEXT["S"], int(key_row["eval_S"]))]
    for i in range(1, 11):
        rid = sheet_row[f"req{i}_id"]
        if rid and key_row[f"eval_req{i}"] != "":
            out.append((f"req{i}", f"Judging only the JSON object: is this requirement satisfied?  [{rid}] "
                                   f"{sheet_row[f'req{i}_text']}", int(key_row[f"eval_req{i}"])))
    if key_row["family"] == "fact":
        out.append(("QA", QTEXT["QA"], int(key_row["eval_QA"] == "True")))
    out.append(("J", QTEXT["J"], int(key_row["eval_J"])))
    return out




def ai_label(ai_row, jkey):
    col = AI_COL.get(jkey, f"A_{jkey}_satisfied")
    return lab(ai_row.get(col))




def write_sheet(tag, ai, sheet):
    cols = [c for c in next(iter(sheet.values())) if c == "item" or c.startswith("A_")]
    with open(V / f"annotations_AI-{tag}.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for item in sheet:
            r = ai[item]
            w.writerow({c: (item if c == "item" else r.get(c, "")) for c in cols})




def prepare():
    sheet, key = load_sheet(), load_key()
    A, B = load_ai("A"), load_ai("B")
    missing = [i for i in sheet if i not in A or i not in B]
    if missing:
        sys.exit(f"AI annotations missing for {len(missing)} items: {missing[:10]}")
    write_sheet("A", A, sheet)
    write_sheet("B", B, sheet)
    flagged, clean = {}, []
    stats = {"items": len(sheet), "judgments": 0, "A_missing_or_q": 0, "B_missing_or_q": 0}
    for item in sheet:
        disputed = []
        for jkey, q, ev in judgments(sheet[item], key[item]):
            a, b = ai_label(A[item], jkey), ai_label(B[item], jkey)
            stats["judgments"] += 1
            stats["A_missing_or_q"] += a is None
            stats["B_missing_or_q"] += b is None
            if a != ev or b != ev:
                disputed.append(jkey)
        if disputed:
            flagged[item] = disputed
        else:
            clean.append(item)
    rng = random.Random(20261129)
    audit = sorted(rng.sample(clean, min(30, len(clean))))
    items, hidden = [], {}
    order = sorted(list(flagged) + audit)
    rng.shuffle(order)
    for item in order:
        s, k = sheet[item], key[item]
        js = judgments(s, k)
        keep = flagged.get(item) or [j for j, _, _ in js]
        qs = [{"key": j, "text": q} for j, q, _ in js if j in keep]
        items.append({"item": item, "language": s["language"], "family": s["task_family"], "prompt": s["prompt"],
                      "response": s["response"], "questions": qs})
        hidden[item] = {"set": "flagged" if item in flagged else "audit",
                        "questions": {j: {"evaluator": ev, "A": ai_label(A[item], j), "B": ai_label(B[item], j)}
                                      for j, _, ev in js if j in keep}}
    (V / "adjudication_items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    (V / "adjudication_key.json").write_text(json.dumps(hidden, indent=1), encoding="utf-8")
    n_q = sum(len(x["questions"]) for x in items)
    stats.update({"flagged_items": len(flagged), "audit_items": len(audit), "adjudication_items": len(items),
                  "adjudication_questions": n_q,
                  "flagged_by_judgment": {j: sum(j == d or (j == "req" and d.startswith("req")) for v in flagged.values()
                                                 for d in v) for j in ("R0", "Rr", "S", "req", "QA", "J")}})
    (V / "prepare_summary.json").write_text(json.dumps(stats, indent=1))
    build_html(items)
    print(json.dumps(stats, indent=1))




PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>GMTW-Ro evaluator validation - adjudication</title>
<style>
body{font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:1100px;margin:0 auto;padding:1em;background:#fafafa}
.card{background:#fff;border:1px solid #ccc;border-radius:8px;padding:1em;margin:1.2em 0}
.done{border-color:#2a7d2a;box-shadow:0 0 0 2px #2a7d2a33}
pre{white-space:pre-wrap;word-break:break-word;background:#f3f3f3;padding:.6em;border-radius:6px;font-size:13px;max-height:460px;overflow:auto}
.q{margin:.5em 0;padding:.4em;border-left:3px solid #1f5a96;background:#f6f9fc}
.q label{margin-right:1.2em;cursor:pointer}
#bar{position:sticky;top:0;background:#fff;padding:.6em;border-bottom:1px solid #ccc;z-index:2}
h3{margin:.2em 0}.meta{color:#555}
textarea{width:100%;height:2.4em}
</style></head><body>
<div id="bar"><b>Annotator initials:</b> <input id="who" size="6" placeholder="BM">
 &nbsp; <span id="prog"></span> &nbsp; <button onclick="dl()">Download CSV</button>
 &nbsp; <small>Answers are saved in this browser automatically. Judge only the final JSON object; see GUIDELINES.md.</small></div>
<p>For each response answer only the questions shown, <b>y</b> / <b>n</b> / <b>?</b> (? = genuinely undecidable; say why in the note).
You do not see the automatic evaluator's verdicts or any other annotator's answers. Do not discuss items with the other adjudicator until both of you have finished.</p>
<div id="items"></div>
<script type="application/json" id="data">__DATA__</script>
<script>
const items=JSON.parse(document.getElementById('data').textContent);
const who=document.getElementById('who');
who.value=localStorage.getItem('gmtw_who')||'';
who.onchange=()=>{localStorage.setItem('gmtw_who',who.value.trim());};
const key=()=> 'gmtw_adj_'+(who.value.trim()||'anon');
let st=JSON.parse(localStorage.getItem(key())||'{}');
who.addEventListener('change',()=>{st=JSON.parse(localStorage.getItem(key())||'{}');render();});
function esc(s){const d=document.createElement('div');d.textContent=s;return d.innerHTML;}
function render(){
 const c=document.getElementById('items');c.innerHTML='';
 items.forEach((it,n)=>{
  const d=document.createElement('div');d.className='card';d.id=it.item;
  let h=`<h3>${n+1} / ${items.length} &mdash; ${it.item}</h3><divclass="meta">language:<b>${it.language}</b> &middot; task: <b>${it.family}</b></div>`;
  h+=`<details><summary>Prompt (what the model saw)</summary><pre>${esc(it.prompt)}</pre></details>`;
  h+=`<div><b>Response</b></div><pre>${esc(it.response)}</pre>`;
  it.questions.forEach(q=>{
   const v=(st[it.item]||{})[q.key]||'';
   h+=`<div class="q">${esc(q.text)}<br>`+['y','n','?'].map(o=>`<label><input type="radio" name="${it.item}|${q.key}" value="${o}" ${v===o?'checked':''}> ${o}</label>`).join('')+`</div>`;
  });
  h+=`<textarea placeholder="note (optional; required for ?)" data-note="${it.item}">${esc((st[it.item]||{}).__note||'')}</textarea>`;
  d.innerHTML=h;c.appendChild(d);
 });
 c.querySelectorAll('input[type=radio]').forEach(r=>r.onchange=e=>{const [i,k]=e.target.name.split('|');(st[i]=st[i]||{})[k]=e.target.value;save();});
 c.querySelectorAll('textarea').forEach(t=>t.oninput=e=>{const i=e.target.dataset.note;(st[i]=st[i]||{}).__note=e.target.value;save();});
 prog();
}
function save(){localStorage.setItem(key(),JSON.stringify(st));prog();}
function prog(){let a=0,t=0;items.forEach(it=>{let ok=true;it.questions.forEach(q=>{t++;if((st[it.item]||{})[q.key])a++;else ok=false;});const el=document.getElementById(it.item);if(el)el.classList.toggle('done',ok);});document.getElementById('prog').textContent=`${a} / ${t} answers`;}
function dl(){
 const w=who.value.trim();if(!w){alert('Enter your initials first');return;}
 const rows=[['adjudicator','item','question','answer','note']];
 items.forEach(it=>it.questions.forEach(q=>rows.push([w,it.item,q.key,(st[it.item]||{})[q.key]||'',(st[it.item]||{}).__note||''])));
 const csv=rows.map(r=>r.map(x=>'"'+String(x).replace(/"/g,'""')+'"').join(',')).join('\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv'}));a.download=`adjudication_${w}.csv`;a.click();
}
render();
</script></body></html>"""




def build_html(items):
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    (V / "adjudication.html").write_text(PAGE.replace("__DATA__", data), encoding="utf-8")




def kappa(pairs):
    n = len(pairs)
    if not n:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0




def rates(pairs):
    """pairs = (truth, evaluator)."""
    h0 = [e for h, e in pairs if h == 0]
    h1 = [e for h, e in pairs if h == 1]
    return (sum(h0) / len(h0) if h0 else float("nan"), sum(1 - e for e in h1) / len(h1) if h1 else float("nan"))




def boot(units, fn, n=5000, seed=42):
    """units: list of per-item lists of (truth, evaluator) pairs; resamples items."""
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        s = [p for u in rng.choices(units, k=len(units)) for p in u]
        v = fn(s) if s else float("nan")
        if v == v:
            vals.append(v)
    vals.sort()
    return (vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]) if vals else (float("nan"),) * 2




def cp_upper(k, n, alpha=0.05):
    """One-sided Clopper-Pearson upper bound for k/n."""
    if n == 0:
        return float("nan")
    if k == n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        tail = sum(math.comb(n, i) * mid ** i * (1 - mid) ** (n - i) for i in range(k + 1))
        lo, hi = (mid, hi) if tail > alpha else (lo, mid)
    return hi




def read_adj(p):
    with open(p, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    return {(r["item"], r["question"]): lab(r["answer"]) for r in rows}, (rows[0]["adjudicator"] if rows else p)




def finalize(args):
    resolved = {}
    if "--resolved" in args:
        i = args.index("--resolved")
        resolved, _ = read_adj(args[i + 1])
        args = args[:i] + args[i + 2:]
    adjs = [read_adj(a) for a in args]
    sheet, key = load_sheet(), load_key()
    A, B = load_ai("A"), load_ai("B")
    hidden = json.loads((V / "adjudication_key.json").read_text())
    human, unresolved, inter = {}, [], []
    for item, h in hidden.items():
        for j in h["questions"]:
            vals = [a[0].get((item, j)) for a in adjs]
            if len(adjs) == 2 and None not in vals:
                inter.append(tuple(vals))
            if (item, j) in resolved and resolved[(item, j)] is not None:
                human[(item, j)] = resolved[(item, j)]
            elif vals and all(v is not None for v in vals) and len(set(vals)) == 1:
                human[(item, j)] = vals[0]
            else:
                unresolved.append({"item": item, "question": j, **{f"adj{n + 1}": v for n, v in enumerate(vals)}})
    if unresolved:
        p = V / "to_resolve.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(unresolved[0]))
            w.writeheader()
            w.writerows(unresolved)
        sys.exit(f"{len(unresolved)} adjudicated judgments lack an agreed human label; resolve them in {p} "
                 f"(columns adjudicator,item,question,answer) and rerun with --resolved")
    final, units = {}, {}
    for item in sheet:
        for j, _, ev in judgments(sheet[item], key[item]):
            t = human.get((item, j), ev)  # unadjudicated: evaluator and both AI annotators agree
            final[(item, j)] = t
            units.setdefault(j if not j.startswith("req") else "requirement", {}).setdefault(item, []).append((t, ev))
    rows = []
    for j in ("J", "S", "R0", "Rr", "requirement", "QA"):
        u = list(units[j].values())
        pairs = [p for x in u for p in x]
        fpr, fnr = rates(pairs)
        acc = sum(a == b for a, b in pairs) / len(pairs)
        rows.append({"judgment": j, "n": len(pairs), "agreement": round(acc, 3),
                     "agreement_ci": "[%.3f, %.3f]" % boot(u, lambda s: sum(a == b for a, b in s) / len(s)),
                     "kappa": round(kappa(pairs), 3), "kappa_ci": "[%.3f, %.3f]" % boot(u, kappa),
                     "evaluator_FPR": round(fpr, 3), "FPR_ci": "[%.3f, %.3f]" % boot(u, lambda s: rates(s)[0]),
                     "evaluator_FNR": round(fnr, 3), "FNR_ci": "[%.3f, %.3f]" % boot(u, lambda s: rates(s)[1]),
                     "final_positive_rate": round(sum(t for t, _ in pairs) / len(pairs), 3),
                     "n_changed_from_evaluator": sum(a != b for a, b in pairs)})
    # stratum-weighted (population) agreement for J
    cells = json.loads((HV / "sample_manifest.json").read_text())["cells"]
    num = den = 0.0
    for item in sheet:
        k = key[item]
        c = cells[f"{k['split']}|{k['lang']}|{k['family']}|J={k['eval_J']}"]
        w = c["pool"] / c["sampled"]
        num += w * (final[(item, "J")] == int(k["eval_J"]))
        den += w
    # AI quality
    ai = {}
    for tag, R in (("A", A), ("B", B)):
        adj_pairs = [(human[(i, j)], ai_label(R[i], j)) for (i, j) in human if ai_label(R[i], j) is not None]
        ai[tag] = {"adjudicated_n": len(adj_pairs), "accuracy_on_adjudicated": round(sum(a == b for a, b in adj_pairs) / len(adj_pairs), 3)}
    ab = [(ai_label(A[i], j), ai_label(B[i], j)) for i in sheet for j, _, _ in judgments(sheet[i], key[i])
          if ai_label(A[i], j) is not None and ai_label(B[i], j) is not None]
    audit_q = [(i, j) for i, h in hidden.items() if h["set"] == "audit" for j in h["questions"]]
    overturn = sum(human[(i, j)] != hidden[i]["questions"][j]["evaluator"] for i, j in audit_q)
    audit_items = [i for i, h in hidden.items() if h["set"] == "audit"]
    overturn_items = sum(any(human[(i, j)] != hidden[i]["questions"][j]["evaluator"] for j in hidden[i]["questions"])
                         for i in audit_items)
    nums = {"n_items": len(sheet), "n_adjudicators": len(adjs),
            "flagged_items": sum(h["set"] == "flagged" for h in hidden.values()), "audit_items": len(audit_items),
            "adjudicated_judgments": len(human),
            "inter_adjudicator_kappa": round(kappa(inter), 3) if inter else None,
            "inter_adjudicator_agreement": round(sum(a == b for a, b in inter) / len(inter), 3) if inter else None,
            "AI_A_vs_B_kappa": round(kappa(ab), 3), "AI_A_vs_B_agreement": round(sum(a == b for a, b in ab) / len(ab), 3),
            "AI": ai, "audit_judgments": len(audit_q), "audit_overturned_judgments": overturn,
            "audit_overturned_items": overturn_items,
            "audit_item_overturn_upper95": round(cp_upper(overturn_items, len(audit_items)), 3),
            "J_agreement_population_weighted": round(num / den, 3)}
    with open(V / "validation_report.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (V / "validation_numbers.json").write_text(json.dumps(nums, indent=1))
    names = {"J": "$J$ (task fully solved)", "S": "$S$ (keys and types)", "R0": "$R_0$ (valid as written)",
         "Rr": "$R_r$ (recoverable)", "requirement": "Individual requirements", "QA": "Factual answer"}
    tex = [" & ".join([names[r["judgment"]], str(r["n"]), f"{r['agreement']:.3f}", f"{r['kappa']:.3f}\\,\\ci{{{r['kappa_ci'][1:-1].split(', ')[0]}}}{{{r['kappa_ci'][1:-1].split(', ')[1]}}}",
                       f"{r['evaluator_FPR']:.3f}", f"{r['evaluator_FNR']:.3f}", str(r["n_changed_from_evaluator"])]) + " \\\\"
           for r in rows]
    (REPO / "revision/tables/validation.tex").write_text("\n".join(tex) + "\n", encoding="utf-8")
    for r in rows:
        print(r)
    print(json.dumps(nums, indent=1))




def make_md():
    """Editable plain-text adjudication file (for working directly in VS Code, no download/upload)."""
    items = json.loads((V / "adjudication_items.json").read_text(encoding="utf-8"))
    out = ["# Joint adjudication - GMTW-Ro evaluator validation", "",
           "Adjudicators (initials, comma-separated) → ", "",
           "Edit this file directly in VS Code and save as you go. For every question, type y, n or ? after the arrow",
           "(? only if genuinely undecidable; then explain in the Note line). Judge ONLY the last JSON object in the",
           "response, following ../human_validation/GUIDELINES.md. You do not see the evaluator's or the AI's labels.",
           "For each item, also record whether you used a translation tool (y/n), so the paper can report it.",
           "Do not edit anything else (headings, item IDs, question tags).", ""]
    for n, it in enumerate(items, 1):
        out += ["---", f"## {n}/{len(items)} | {it['item']} | language: {it['language']} | task: {it['family']}", "",
                "Translation tool used for this item (y/n) → ", "", "### Prompt", "`````text", it["prompt"], "`````", "",
                "### Response", "`````text", it["response"], "`````", "", "### Questions"]
        for q in it["questions"]:
            out.append(f"- [{q['key']}] {q['text']} → ")
        out += ["", "Note → ", ""]
    (V / "adjudication_joint.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("wrote", V / "adjudication_joint.md", len(items), "items")




def md_to_csv(md):
    """Parse the edited adjudication_joint.md into the CSV format used by `finalize`."""
    import re
    text = pathlib.Path(md).read_text(encoding="utf-8")
    who = re.search(r"^Adjudicators \(initials, comma-separated\) → *(.*)$", text, re.M).group(1).strip()
    if not who:
        sys.exit("fill in the adjudicators' initials at the top of the file")
    rows, transl, blank = [], {}, []
    for sec in text.split("\n---\n")[1:]:
        item = re.search(r"^## \d+/\d+ \| (H\d+) ", sec, re.M).group(1)
        body = re.sub(r"`````text\n.*?\n`````", "", sec, flags=re.S)  # ignore prompt/response text
        t = re.search(r"^Translation tool used for this item \(y/n\) → *(.*)$", body, re.M).group(1).strip()
        transl[item] = t
        note = re.search(r"^Note → *(.*)$", body, re.M).group(1).strip()
        for m in re.finditer(r"^- \[(\w+)\] .* → *(.*)$", body, re.M):
            a = m.group(2).strip().lower()
            if a not in ("y", "n", "?"):
                blank.append(f"{item}:{m.group(1)}")
            rows.append({"adjudicator": who, "item": item, "question": m.group(1), "answer": a, "note": note})
    if blank:
        sys.exit(f"{len(blank)} questions unanswered or not y/n/?: {blank[:10]}")
    out = V / "adjudication_joint.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["adjudicator", "item", "question", "answer", "note"])
        w.writeheader()
        w.writerows(rows)
    (V / "adjudication_translation.json").write_text(json.dumps(
        {"adjudicators": who, "items": len(transl), "translation_used": sum(v.lower() == "y" for v in transl.values()),
         "per_item": transl}, indent=1))
    print(f"{len(rows)} answers from {who} -> {out}; translation used on "
          f"{sum(v.lower() == 'y' for v in transl.values())}/{len(transl)} items")




if __name__ == "__main__":
    if sys.argv[1:2] == ["prepare"]:
        prepare()
    elif sys.argv[1:2] == ["make-md"]:
        make_md()
    elif sys.argv[1:2] == ["md2csv"]:
        md_to_csv(sys.argv[2] if len(sys.argv) > 2 else V / "adjudication_joint.md")
    elif sys.argv[1:2] == ["finalize"]:
        finalize(sys.argv[2:])
    else:
        sys.exit(__doc__)



