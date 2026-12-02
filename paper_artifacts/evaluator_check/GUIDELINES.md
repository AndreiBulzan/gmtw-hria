# Human validation of the corrected GMTW-Ro evaluator — annotation guideline


Purpose: estimate how often the automatic evaluator agrees with careful human judgment on whether a
model response (a) contains a usable final JSON object, (b) has the required keys and value types,
(c) satisfies each stated requirement, and (d) fully solves the task. The evaluator's verdicts are
hidden from you; please do not look at `answer_key.csv`.


## Who
Two annotators, working independently. Romanian items require a native or fluent Romanian speaker;
English items an English-proficient annotator; German items a German-proficient annotator (if no
German speaker is available, mark German items `skip` in `A_notes` and leave the rest blank).


## Material
`annotation_sheet.csv` (UTF-8, opens in Excel/LibreOffice). One row per item:
`prompt` (exactly what the model saw), `response` (exactly what it produced), `task_family`,
`language`, and up to ten requirements `reqK_id` / `reqK_text`. Requirement texts come from the task
definition; structural requirements (IDs starting with `G_`) are given in English.


Fill only the columns starting with `A_`. Use `y`, `n`, or `?` (genuinely undecidable — explain in
`A_notes`). Leave requirement columns blank when `reqK_id` is empty.


## Questions, in order
1. **A_final_json_present_and_valid_as_written** — Is the *last* JSON object in the response valid JSON
   exactly as written (straight quotes, no trailing commas, no comments, nothing cut off)? Ignore prose
   before it. If the response contains several objects, judge only the last one. A Markdown code fence
   around it is fine.
2. **A_json_usable_after_minor_fixes** — If you answered `n` above: could a program recover the
   intended object with purely mechanical fixes (typographic quotes → straight quotes, a missing closing
   brace, a trailing comma)? Answer `y` if the last object is valid as written.
3. **A_required_keys_and_types_ok** — Does that (possibly mechanically fixed) object have exactly the
   keys the prompt's JSON format asks for — no missing and no extra keys — with the right value
   types (travel: a list of attraction names per day; schedule/recipe: one name or null per slot;
   fact: a string answer)? Day/slot/meal keys written in the prompt's language or in English are fine
   (e.g. `Monday_morning` for `luni_dimineață`).
4. **A_reqK_satisfied** — For each listed requirement, judging **only the JSON object** (not the prose),
   is it satisfied? Entities may be named by ID, by their Romanian name, or by their translated name, as
   long as the reference is unambiguous. If the object is unusable (question 2 = `n`), answer `n`.
5. **A_fact_answer_correct** (fact items only) — Is the answer in the JSON correct *for the question
   asked*, using the context given in the prompt? Accept any wording that a fluent reader would consider
   the same answer (e.g. "Black Sea" for "Marea Neagră", "1 decembrie" for "1 Decembrie", "2 million" for
   "aproximativ 2 milioane"). An answer to a different question in the context is `n`.
6. **A_task_fully_solved** — Considering only the JSON object: is it a complete, correct solution
   (questions 3 and every 4 are `y`, and for fact items question 5 is `y`)? Do **not** judge the
   explanation, response language, or response order here.


## Things the evaluator deliberately does not judge (do not let them affect questions 1–6)
Quality or truthfulness of the prose explanation; whether the explanation matches the JSON; whether
the response is in the requested language; whether the explanation comes before the JSON. If any of
these is clearly violated, note it in `A_notes` (e.g. `prose contradicts JSON`, `wrong language`) — they
are reported separately.


## Practicalities
About 1–2 minutes per item (256 items ≈ 5–8 hours per annotator). Work in batches; do not discuss
items with the other annotator until both sheets are complete. Save as `annotations_<initials>.csv`
in this folder, keeping the `item` column.


## After annotation
    python results/followup/code/rev_human_agreement.py results/followup/REV/human_validation/annotations_XX.csv [annotations_YY.csv]
reports, for J, S, R0, recoverability, each requirement and factual correctness: raw agreement with the
evaluator, Cohen's κ, the evaluator's false-positive and false-negative rates against the human
label (with 95% bootstrap intervals over items), and inter-annotator κ when two sheets are given.
Disagreements are listed in `disagreements.csv` for adjudication. The sample is stratified by
condition × family × evaluator verdict (8 per cell), so report per-stratum rates or reweight to the
population with `sample_manifest.json` (cell pool sizes) before quoting population-level error rates.



