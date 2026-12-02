#!/usr/bin/env bash
# One academic-suite run (OpenLLM-Ro ladder) with the chat-mode Winogrande workaround.
#
#   GPU=1 bash academic_one.sh <name> <model_path> <chat 0|1> <attn eager|default> [tokenizer]
#
# Same protocol as b1_worker.sh (harness 77e8ac48, LIMIT 2000, seed 1234, batch 16,
# --log_samples). Raw output -> $RUNS/<name>/ (DataLake); results JSON + provenance +
# log copied to $DEST/<name>/. Resumable (finished rungs are skipped by the runner).
set -uo pipefail
: "${GPU:?set GPU}"
NAME="$1"; MODEL="$2"; CHAT="$3"; ATTNARG="$4"; TOK="${5:-}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
E=/data/workspace/bmorariu/followup_envs
RUNS="${RUNS:?set RUNS}"; DEST="${DEST:?set DEST}"
mkdir -p "$RUNS" "$DEST"
export PATH="$E/rollm/bin:$PATH" HF_HOME=/tmp/bm_hf_home HF_DATASETS_CACHE=/tmp/bm_hf_home/datasets
export CUDA_VISIBLE_DEVICES="$GPU" PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export ROLLM="$E/lm-evaluation-harness" OUTDIR="$RUNS" LIMIT=2000 BATCH=16
ATTN_V=""; [ "$ATTNARG" = "eager" ] && ATTN_V=eager
rc=0
if [ "$CHAT" = "1" ]; then
  CHAT=1 ATTN="$ATTN_V" TOKENIZER="$TOK" RUNGS=0 \
    TASKS=_ro_arc_challenge,_ro_mmlu,_ro_hellaswag,_ro_truthfulqa \
    bash "$REPO/repair_study/retention/run_rollm_eval.sh" "$MODEL" "$NAME" > "$RUNS/stdout_$NAME.log" 2>&1 || rc=$?
  CHAT=1 ATTN="$ATTN_V" TOKENIZER="$TOK" RUNGS="1 3 5 10 25" \
    bash "$REPO/repair_study/retention/run_rollm_eval.sh" "$MODEL" "$NAME" >> "$RUNS/stdout_$NAME.log" 2>&1 || rc=$?
else
  CHAT=0 ATTN="$ATTN_V" TOKENIZER="$TOK" \
    bash "$REPO/repair_study/retention/run_rollm_eval.sh" "$MODEL" "$NAME" > "$RUNS/stdout_$NAME.log" 2>&1 || rc=$?
fi
mkdir -p "$DEST/$NAME"
(cd "$RUNS/$NAME" && find . -name "results_*.json" -o -name "provenance_*.txt" -o -name "log_*.txt" \
   | while read -r f; do mkdir -p "$DEST/$NAME/$(dirname "$f")"; cp -f "$f" "$DEST/$NAME/$f"; done)
n=$(find "$RUNS/$NAME" -name "results_*.json" | wc -l)
echo "academic $NAME rc=$rc rungs_with_results=$n/6"
[ "$n" -eq 6 ]



