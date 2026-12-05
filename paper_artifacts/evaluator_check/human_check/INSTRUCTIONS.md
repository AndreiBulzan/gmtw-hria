# Human check of the evaluator: instructions


Two readers, 32 model responses each (292 yes/no questions, about 1-1.5 hours). Each reader fills in their OWN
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



