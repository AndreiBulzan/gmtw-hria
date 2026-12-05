# Amendment A2: a recipe dish must be listed for its meal (2026-12-04; applied to the paper 2026-12-05)


Everything in this folder is new. The score files and the analysis scripts in `results/followup/code/` are unchanged.
On 2026-12-05 the tables, `numbers.json` and figures produced here were copied into `revision/` and the manuscript,
supplement and response letter were updated (see `revision/README.md`, "Rebuild"). `paper_artifacts/` publishes
this folder without `tables/` and `figures/` (`results/followup/code/rev_export_github.py`); in a clone without
`revision/`, `--check` compares the 22 CSV/JSON outputs only.


## Defect and fix
Recipe prompts ask for "one dish for breakfast, lunch, and dinner from the options below" and list the dishes under
each meal; the world stores the same lists (`payload["available_dishes"]`, one meal per dish in all 175 recipe
worlds). The frozen evaluator's dish check (`G_VALID_DISHES`, `check_valid_entity_ids`) only asks whether a dish
exists, so serving a lunch dish at dinner passed. Example: validation item H246 (`base_romistral-dpo_standard`,
`recipe_000402`) serves "Paste cu sos de roșii" (lunch list) as `day2_cina` and was scored fully correct, by the
evaluator and by both AI annotation runs.


**A2** (`code/rev_meal_amendment.py`) keeps the inherited check and, in recipe worlds only, also requires every dish
under a `dayN_<meal>` key (meal names in RO/EN/DE) to be in that meal's list. Same requirement ID and count, same
parser, resolver and schema rule; travel, schedule and factual worlds are untouched. A2 builds on A1. The module is a
wrapper (like A1): `amended()` swaps the check inside a block, and `python rev_meal_amendment.py --split ...
--outputs ... --out-dir ...` scores a new output file with A1 + A2.


The published scores are not rescored into new folders. `meal_corrections.csv` lists every stored task whose dish
check A2 fails, and the analyses apply that list when loading (`rev_meal_reanalysis.py`).


## Files
| file | content |
|---|---|
| `code/rev_meal_amendment.py` | A2 (check, context manager, runner) |
| `code/test_rev_meal_amendment.py` | 6 tests incl. the H246 regression; 5 fail with A2 disabled |
| `code/rev_meal_corrections.py` | builds `meal_corrections.csv` and `meal_check.json` over the 160 published runs |
| `code/rev_meal_reanalysis.py` | reruns the analyses with the corrections; `--check` reproduces the pre-A2 outputs |
| `code/rev_meal_legacy.py` | A2 for the original repair adapters and corpus ablations quoted in Table S4 (not in the published run set) |
| `legacy_original_adapters.json` | their J before/after A2 (original adapters 36.4–65.6%; ablations 55.6–57.8% vs 55.0% full mix) |
| `meal_corrections.csv` | 1,820 changed tasks (783 eligible): run, task, J and T before/after, offending slot and dish |
| `meal_check.json` | per run and per group: recipe J=1 before, changed, J before/after |
| `reproduction_check.json` | `--check` result: 49/49 pre-A2 outputs reproduced byte for byte without corrections |
| `primary/`, `sensitivity_budget_kept/` | `rev_stats.py`, `rev_decomp.py` and repaired-vs-parent outputs under policy P1 / budget kept (same file names as in `REV/`) |
| `B5_vs_free.csv` | constrained vs free decoding (as `B5/B5_vs_free.csv`) |
| `validation_ai/` | evaluator vs AI annotation agreement (as `REV/validation_ai/validation_ai_only.*`) |
| `feasibility/` | `summary.json` (stored-response counts), `witnesses_A2_check.json` |
| `tables/` | the table bodies that A2 changes (19 `.tex`) and `numbers.json`, now also in `revision/tables/`; `table_changes.diff`; `before/`: the pre-A2 versions of these 20 files |
| `figures/` | the three manuscript figures redrawn |


## Rerun (evaluator environment; about 3 min each step)
    E=/data/workspace/bmorariu/followup_envs/gmtw_rescore/bin/python; export PYTHONDONTWRITEBYTECODE=1
    cd results/followup/REV/amendment_A2_meal_lists/code
    $E -X utf8 -m unittest test_rev_meal_amendment
    $E -X utf8 rev_meal_corrections.py
    $E -X utf8 rev_meal_legacy.py
    $E -X utf8 rev_meal_reanalysis.py --check
    $E -X utf8 rev_meal_reanalysis.py


## Checks
- For every stored recipe record of the 160 runs, the frozen evaluator (with A1) reproduces the stored record from
  the saved response, and the A2 runner equals the stored record with only the dish check failed exactly where A2
  finds a dish outside its meal's list.
- Without corrections, the wrapped analyses reproduce all 49 pre-A2 outputs byte for byte (statistics under both
  budget policies, B5, validation, feasibility counts, all LaTeX tables and `numbers.json`; tables that A2 changes are
  compared with `tables/before/`).
- All 678 feasibility witnesses still pass under A2.
- None of the 32 items in `revision/human_check/` is affected, so the reader-vs-evaluator comparison is the same
  with or without A2.


## What changes
Recipe answers scored fully correct that serve a dish outside its meal's list:


| runs | recipe J=1 | wrong meal | run J change, median / largest (pts) |
|---|---|---|---|
| archived (36) | 927 | 73 | −0.2 / −2.7 |
| repair study base (16) / repaired (48) | 273 / 1,301 | 22 / 128 | 0.0 / −1.6; −0.4 / −3.0 |
| parents (8) | 236 | 3 | 0.0 / −0.5 |
| Llama-3.1/Gemma-2 pairs (20) | 599 | 16 | 0.0 / −1.1 |
| EN/DE runs (16) | 509 | 35 | −0.2 / −2.1 |
| constrained decoding (16) | 315 | 165 | −1.1 / −11.2 |


Effect on the article (pre-A2 text → with A2; all applied to `revision/` on 2026-12-05):
- **Repair, standard ΔJ:** +13.8 to +41.0 on 7/8 → **+13.4 to +40.4** on 7/8; RoLlama2 −0.5 → −1.4 (n.s.).
  ΔT still positive and Holm-significant on 16/16 (RoLlama2 standard +0.048, p_Holm 0.030). Manuscript l.53, l.275;
  response letter l.12.
- **Constrained decoding (l.311, response l.151):** "−13.2 to +12.3; lowers J on four checkpoints, one unchanged,
  raises on three" → **−19.4 to +11.9; lowers on six, raises on two** (RoMistral-SFT +11.9, RoGemma-7B +7.1).
  RoLlama3.1 goes from +5.0 to −3.6 (both n.s.); RoGemma2-DPO from −4.3 (n.s.) to −15.3 (significant). The other
  claims hold: repaired exceeds constrained by ≥14 points except RoLlama2; T falls on four checkpoints. The generation
  schema allowed any string in any meal slot and listed the meals alphabetically (`cina` first), which the text should
  disclose.
- **Repaired vs parent, RO standard (l.313, response l.80–83):** 55.9/55.1/64.9/66.5 vs 66.2/61.0/70.1 (−10.3, −5.9,
  −5.2, −3.6; three significant) → **53.2/54.9/64.6/65.7 vs 66.2/60.7/70.1 (−13.0 [−17.0, −9.1], −5.9, −5.5, −4.4);
  all four significant** (RoGemma2-SFT p_Holm 0.092 → 0.030).
- **Parent vs adapted:** all contrasts move by ≤1.6 points and stay Holm-significant (16/16). Archived Romanian
  standard gaps: Llama −35.8 → −35.6, Gemma −40.0 → −40.4.
- **Repair decomposition (l.277):** share of the standard gain from baseline schema failures 70–79% on three
  checkpoints → 71–78% (70.8–78.5%, as rounded in Table 8); 43% on two → 41–42%; Gemma-2 9–12% unchanged (9.1–11.7%).
- **AI-annotation agreement (l.182 via `numbers.json`; response l.17, l.143):** J 0.927 → **0.910**, κ 0.85 → 0.82
  [0.75, 0.89], population-weighted 0.943 → 0.934, DE 0.875 → 0.859; evaluator-fail/AI-pass 18 → 22. The 4 new ones are
  wrong-meal dishes the AI annotation also accepted. The evaluator still never passes a task the annotation fails.
- **Feasibility:** witnesses 438/438 and 240/240 unchanged; worlds solved by a stored response 419/184 → 419/**183**
  (`recipe_hard_010320`; response l.101).
- Changed tables: `arch_std`, `arch_adv`, `ctrl_std`, `ctrl_adv`, `ctrl_contrasts`, `arch_contrasts`, `ctrl_xling`,
  `arch_xling`, `ctrl_did`, `arch_did`, `repair_levels_std`, `repair_levels_adv`, `repair_effects`, `alternatives`,
  `family`, `retrain`, `rep_vs_parent`, `sens_budget`, `validation` (see `tables/table_changes.diff`); all three figures.
- **Table S4:** both the original and the retrained adapters are now scored with A2; the retrained adapters remain
  within 5 points (max 4.5) of the original repaired J; the ablation range becomes 55.6–57.8% against 55.0%.



