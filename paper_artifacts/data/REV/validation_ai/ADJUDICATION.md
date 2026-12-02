# Status: no human adjudication was performed


The human-adjudication step designed here (`adjudication.html`, `adjudication_joint.md`) was not carried out by
the authors. `adjudication_joint.md` was filled in by an AI assistant session (2026-11-29), not by people; its
answers are NOT human judgments and are not used in any reported number.


The article instead reports an evaluator consistency check against the AI annotation only (runs A and B):
`code/rev_validation_ai.py` -> `validation_ai_only.{csv,json}` and `revision/tables/validation.tex`
(Supplementary Table S12). The disagreements were inspected with the help of the same language model and checked
deterministically against the task definitions; this revealed amendment A1 (German displayed-name aliases,
`code/rev_eval_amendment.py`) and policy P1 (Romanian adversarial budget not scored, `code/rev_stats.py`).


Files kept on the authors' server for the record, not in the public package: `adjudication.html`,
`adjudication_items.json`, `adjudication_key.json`, `prepare_summary.json` (the unused adjudication design) and
`adjudication_joint.md` (AI-filled; not human data).



