#!/usr/bin/env bash
# B2 -- weights x template on the two verified pairs. One job = one model x one template mode,
# all languages/splits: standard (500; RO, EN, DE) and adversarial (300; RO, EN).
#
#   GPU=1 bash b2_one.sh <model-tag> <native|none>
#
# Worlds/prompts = the evaluator's own inputs (rescoring/inputs/v0_DE_test.jsonl, hard.jsonl).
# Both pairs ship byte-identical chat templates and vocabularies, so "partner template" equals
# "native template" and is not run separately.
set -euo pipefail
: "${GPU:?set GPU}"
TAG="$1"; MODE="$2"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
RS="$REPO/repair_study"; E=/data/workspace/bmorariu/followup_envs; M=/mnt/DE01/Groundtruth/bmorariu/models
export CUDA_VISIBLE_DEVICES="$GPU" HF_HOME=/tmp/bm_hf_home VLLM_USE_FLASHINFER_SAMPLER=0 TOKENIZERS_PARALLELISM=false
case "$TAG" in
  llama31-parent)  MODEL=$M/meta-llama__Llama-3.1-8B-Instruct@0e9e39f249a16976918f6564b8830bc894c89659 ;;
  llama31-adapted) MODEL=$M/OpenLLM-Ro__RoLlama3.1-8b-Instruct-DPO-2025-04-23@2257eac4e5089508568ce5e7a720c819f86b59db ;;
  gemma2-parent)   MODEL=$M/google__gemma-2-9b-it@11c9b309abf73637e4b6f9a3fa1e92e615547819 ;;
  gemma2-adapted)  MODEL=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-DPO-2025-04-23@c6045617d4b8c315588ff19f8e5e5ed70e37b4f0 ;;
  *) echo "unknown $TAG" >&2; exit 1 ;;
esac
OUT="$REPO/results/followup/B2"; mkdir -p "$OUT/gmtw" "$OUT/rescored"
for spec in "standard:v0_DE_test.jsonl:ro en de" "adversarial:hard.jsonl:ro en"; do
  IFS=: read -r split inst langs <<<"$spec"
  for lang in $langs; do
    N="${TAG}_${MODE}_${split}_${lang}"; O="$OUT/gmtw/${N}_outputs.jsonl"
    if [ ! -s "$O" ]; then
      echo "[$(date -Is)] $N generate"
      (cd "$REPO" && "$E/gpu/bin/python" scripts/run_vllm_batch.py "$RS/rescoring/inputs/$inst" \
         --model-path "$MODEL" --language "$lang" --template-mode "$MODE" --output "$O" \
         --max-tokens 4096 --align-stop-token --gpu-memory-utilization 0.85 --seed 0) > "OUT/gmtw/N.log" 2>&1
    fi
    if [ ! -f "$OUT/rescored/$N/summary.json" ]; then
      rm -rf "$OUT/rescored/$N"
      (cd "$RS/rescoring" && "$E/gmtw_rescore/bin/python" -X utf8 code/rescore_saved_outputs.py \
         --split "$split" --outputs "$O" --out-dir "$OUT/rescored/$N" --label "$N") >> "$OUT/rescore.log" 2>&1
    fi
  done
done
echo "[$(date -Is)] $TAG $MODE DONE"



