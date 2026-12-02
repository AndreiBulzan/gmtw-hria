#!/usr/bin/env bash
# R1_xling -- EN + DE standard GMTW on the checked vLLM path for checkpoints not covered by B2.
# Same settings as code/b2_one.sh (native template, BOS fix, stop-aligned, greedy, bf16, 4096 tokens).
#   GPU=1 bash r1_xling_one.sh <key>
set -euo pipefail
: "${GPU:?set GPU}"
KEY="$1"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
RS="$REPO/repair_study"; E=/data/workspace/bmorariu/followup_envs; M=/mnt/DE01/Groundtruth/bmorariu/models
export CUDA_VISIBLE_DEVICES="$GPU" HF_HOME=/tmp/bm_hf_home VLLM_USE_FLASHINFER_SAMPLER=0 TOKENIZERS_PARALLELISM=false
export VLLM_CACHE_ROOT=/tmp/bm_vllm_cache_$GPU TRITON_CACHE_DIR=/tmp/bm_triton_$GPU
case "$KEY" in
  p-llama3-it)   MODEL=$M/meta-llama__Meta-Llama-3-8B-Instruct@8afb486c1db24fe5011ec46dfbe5b5dccdb575c2 ;;
  p-gemma7-it)   MODEL=$M/google__gemma-7b-it@9c5798d27f588501ce1e108079d2a19e4c3a2353 ;;
  rollama3-dpo)  MODEL=$M/OpenLLM-Ro__RoLlama3-8b-Instruct-DPO-2025-04-23@466399be2655c03a2e0da485a50b00e00db73048 ;;
  romistral-dpo) MODEL=$M/OpenLLM-Ro__RoMistral-7b-Instruct-DPO-2025-04-23@a4149942a6c450d895adaf2f5c1056b2678d1104 ;;
  romistral-sft) MODEL=$M/OpenLLM-Ro__RoMistral-7b-Instruct-2025-04-23@2792fc0278e4b46fe5518614222a70c2ea2a3bf2 ;;
  rollama2-sft)  MODEL=$M/OpenLLM-Ro__RoLlama2-7b-Instruct@a65d9b4afac440b13a28572641ff632cec425584 ;;
  rogemma-dpo)   MODEL=$M/OpenLLM-Ro__RoGemma-7b-Instruct-DPO@de304fdd261f0c329f7d86eb56ab3a99f3b7c778 ;;
  rogemma2-sft)  MODEL=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-2025-04-23@7236b92997983de8d8225ab59f5e7425e79bde0c ;;
  *) echo "unknown $KEY" >&2; exit 1 ;;
esac
OUT="$REPO/results/followup/R1_xling"; mkdir -p "$OUT/gmtw" "$OUT/rescored"
for lang in en de; do
  N="${KEY}_native_standard_${lang}"; O="$OUT/gmtw/${N}_outputs.jsonl"
  if [ ! -s "$O" ]; then
    echo "[$(date -Is)] $N generate"
    (cd "$REPO" && "$E/gpu/bin/python" scripts/run_vllm_batch.py "$RS/rescoring/inputs/v0_DE_test.jsonl" \
       --model-path "$MODEL" --language "$lang" --template-mode native --output "$O" \
       --max-tokens 4096 --align-stop-token --gpu-memory-utilization 0.85 --seed 0) > "OUT/gmtw/N.log" 2>&1
  fi
  if [ ! -f "$OUT/rescored/$N/summary.json" ]; then
    rm -rf "$OUT/rescored/$N"
    (cd "$RS/rescoring" && "$E/gmtw_rescore/bin/python" -X utf8 code/rescore_saved_outputs.py \
       --split standard --outputs "$O" --out-dir "$OUT/rescored/$N" --label "$N") >> "$OUT/rescore.log" 2>&1
  fi
done
echo "[$(date -Is)] $KEY DONE"



