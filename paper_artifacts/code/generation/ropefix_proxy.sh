#!/bin/bash
# ropefix_proxy.sh <GPU> <merged_name> <base_dir> [attn]
# Diagnostic: re-run the MMLU5/GSM8k5 proxy on a merged model whose config.json is replaced by the
# base model's original config.json (weights/tokenizer symlinked, nothing overwritten). Merged dirs
# were saved by transformers 5.13 (rope_parameters), which the harness's transformers 4.53.2 ignores
# (falls back to rope_theta=10000, no rope_scaling).
set -euo pipefail
GPU=$1; NM=$2; BASE=$3; A=${4:-}
REPO=/data/workspace/bmorariu/gmtw-hria; E=/data/workspace/bmorariu/followup_envs
STORE=/mnt/DE01/Groundtruth/bmorariu; SRC=$STORE/merged_models/$NM
OUTDIR=$STORE/followup_runs/RoPEfix; FIX=$OUTDIR/models/$NM
mkdir -p "$FIX" "$OUTDIR"
# hard links: the DataLake mangles absolute symlinks
for f in "$SRC"/*; do b=$(basename "$f"); [ "$b" = config.json ] || { rm -f "$FIX/$b"; ln "$f" "$FIX/$b"; }; done
cp -f "$BASE/config.json" "$FIX/config.json"
export CUDA_VISIBLE_DEVICES=$GPU HF_HOME=/tmp/bm_hf_home PATH="$E/rollm/bin:$PATH" HF_DATASETS_CACHE=/tmp/bm_hf_home/datasets
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True TOKENIZERS_PARALLELISM=false
ROLLM="$E/lm-evaluation-harness" OUTDIR="$OUTDIR" LIMIT=2000 BATCH=16 RUNGS=5 TASKS=_ro_mmlu,_ro_gsm8k CHAT=0 \
  ATTN="$A" TOKENIZER="$BASE" bash "$REPO/repair_study/retention/run_rollm_eval.sh" "$FIX" "${NM}_ropefix_proxy_lim" \
  > "$OUTDIR/stdout_${NM}_ropefix_proxy_lim.log" 2>&1
OUT=$REPO/results/followup/RoPEfix/academic/${NM}_ropefix_proxy_lim
(cd "$OUTDIR/${NM}_ropefix_proxy_lim" && find . -name "results_*.json" -o -name "provenance_*.txt" | while read -r f; do mkdir -p "$OUT/$(dirname "$f")"; cp -f "$f" "$OUT/$f"; done)
echo DONE



