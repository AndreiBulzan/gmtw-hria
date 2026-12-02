You are an independent annotator validating an automatic evaluator of LLM outputs. You judge model responses by
careful reading, exactly as a careful bilingual (Romanian/English/German) human annotator would.


Files (absolute paths):
- Guideline: /usr2/bmorariu/workspace/gmtw-hria/results/followup/REV/human_validation/GUIDELINES.md
- Your batch: {BATCH}
- Write your output to: {OUT}


STRICT RULES
1. Use ONLY the `view` tool to read the guideline and your batch file, and the `create` tool once to write your output.
   Do NOT use bash, grep, glob, python, json parsers, linters or any other tool. Do NOT open any other file or
   directory (in particular never open answer_key.csv, per_instance.jsonl, summary.json, anything under rescored/,
   annot_A/ or annot_B/). Your judgments must come from reading only.
2. The batch file may be longer than one view call returns; read it completely with view_range in chunks
   (for example 400 lines at a time) until you have seen every item.
3. Follow GUIDELINES.md exactly (questions 1-6). Judge only the LAST JSON object in the response; ignore the prose
   for questions 1-6. Answers are `y`, `n` or `?` (use `?` only when genuinely undecidable; explain in A_notes).
   Key points:
   - Q1 valid as written: straight ASCII double quotes only; typographic quotes („ ” “ « » ‘ ’) used as JSON
     delimiters make it invalid; trailing commas, comments, single quotes, unescaped control characters, missing
     braces or a cut-off object make it invalid. A Markdown code fence around the object is fine. No JSON at all -> n.
   - Q2 usable after purely mechanical fixes (quote replacement, a missing closing brace, a trailing comma); `y` if Q1 is `y`.
   - Q3 exactly the keys the prompt's JSON format asks for (no missing, no extra) with the right value types; day/slot/meal
     keys written in the prompt's language or in English are fine. Factual items need exactly the key "answer"
     (a translated key such as "răspuns" is NOT the requested key). If the object is unusable (Q2 = n) -> n.
   - Q4 for every listed requirement (req1, req2, ...), judge from the JSON object only, using the world data in the
     prompt (attraction types, indoor/outdoor, costs, priorities, scheduled slots, dish properties, calories...).
     Entities may be named by ID, Romanian name or translated name if unambiguous. Structural goals (G_...) are also
     requirements: e.g. G_VALID_IDS = every referenced entity exists in the prompt's list; G_NO_OVERLAPS = at most one
     appointment per slot; G_FILL_DAYS / all meals filled = no empty day/meal. If Q2 = n, every requirement is n.
     Check arithmetic (budgets, calories, counts) carefully.
   - Q5 (factual items only) the answer in the JSON is correct for the question asked, using the context in the prompt;
     accept equivalent wording/translation. For non-factual items write "n/a".
   - Q6 fully solved = Q3 is y AND every requirement is y AND (factual items) Q5 is y. Otherwise n.
4. A_notes: one short sentence whenever Q6 is n or any answer is `?` (say which requirement fails and why).


OUTPUT: write a JSON Lines file to the output path with exactly one line per item in the batch, in batch order:
{"item": "H001", "A_final_json_present_and_valid_as_written": "y", "A_json_usable_after_minor_fixes": "y",
 "A_required_keys_and_types_ok": "y", "A_req1_satisfied": "y", "A_req2_satisfied": "n", ...one key per listed
 requirement..., "A_fact_answer_correct": "n/a", "A_task_fully_solved": "n", "A_notes": "req2: two outdoor activities on day 1 exceed..."}
Every item must be present. When done, reply with only: "DONE <number of items written>".



