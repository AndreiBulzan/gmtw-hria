#!/usr/bin/env bash
# Rescore the archived HuggingFace diagnostic generations (new_data/, snapshot 8c4e46ff) with the corrected
# evaluator, one file per checkpoint x language x split -> REV/archived_rescored/<model>_<split>_<lang>.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
E=/data/workspace/bmorariu/followup_envs; OUT="$REPO/results/followup/REV/archived_rescored"
cd "$REPO/repair_study/rescoring"
for spec in "standard:outputs_de_test_ro:ro" "standard:outputs_de_test_en:en" "standard:outputs_de_test_de:de" "adversarial:outputs_hard_ro:ro"; do
  IFS=: read -r split folder lang <<<"$spec"
  for f in "$REPO"/new_data/$folder/${lang}_*.jsonl; do
    m=$(basename "$f" .jsonl); m=${m#${lang}_}; N="${m}_${split}_${lang}"
    [ -f "$OUT/$N/summary.json" ] && continue
    rm -rf "$OUT/$N"
    "$E/gmtw_rescore/bin/python" -X utf8 code/rescore_saved_outputs.py --split "$split" --outputs "$f" --out-dir "$OUT/$N" --label "$N" >> "$OUT/../archived_rescore.log" 2>&1 &
    while [ "$(jobs -r | wc -l)" -ge 12 ]; do sleep 1; done
  done
done
wait



