#!/usr/bin/env bash
# B5 job: one base checkpoint, schema-guided decoding on both splits, scored.
#   GPU=1 bash b5_one.sh <key>
set -euo pipefail
: "${GPU:?set GPU}"
KEY="$1"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
RS="$REPO/repair_study"; C="$REPO/results/followup/code"; E=/data/workspace/bmorariu/followup_envs
M=/mnt/DE01/Groundtruth/bmorariu/models
export CUDA_VISIBLE_DEVICES="$GPU" HF_HOME=/tmp/bm_hf_home VLLM_USE_FLASHINFER_SAMPLER=0 TOKENIZERS_PARALLELISM=false
case "$KEY" in
  rollama31-dpo) MODEL=$M/OpenLLM-Ro__RoLlama3.1-8b-Instruct-DPO-2025-04-23@2257eac4e5089508568ce5e7a720c819f86b59db ;;
  rogemma2-dpo)  MODEL=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-DPO-2025-04-23@c6045617d4b8c315588ff19f8e5e5ed70e37b4f0 ;;
  rogemma2-sft)  MODEL=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-2025-04-23@7236b92997983de8d8225ab59f5e7425e79bde0c ;;
  rollama3-dpo)  MODEL=$M/OpenLLM-Ro__RoLlama3-8b-Instruct-DPO-2025-04-23@466399be2655c03a2e0da485a50b00e00db73048 ;;
  romistral-dpo) MODEL=$M/OpenLLM-Ro__RoMistral-7b-Instruct-DPO-2025-04-23@a4149942a6c450d895adaf2f5c1056b2678d1104 ;;
  romistral-sft) MODEL=$M/OpenLLM-Ro__RoMistral-7b-Instruct-2025-04-23@2792fc0278e4b46fe5518614222a70c2ea2a3bf2 ;;
  rollama2-sft)  MODEL=$M/OpenLLM-Ro__RoLlama2-7b-Instruct@a65d9b4afac440b13a28572641ff632cec425584 ;;
  rogemma-dpo)   MODEL=$M/OpenLLM-Ro__RoGemma-7b-Instruct-DPO@de304fdd261f0c329f7d86eb56ab3a99f3b7c778 ;;
  *) echo "unknown $KEY" >&2; exit 1 ;;
esac
[ -f "$MODEL/MANIFEST.json" ] || { echo "no base model for $KEY" >&2; exit 1; }
OUT="$REPO/results/followup/B5"; mkdir -p "$OUT/gmtw" "$OUT/rescored"
[ -f "$OUT/schemas_adversarial.json" ] || "$E/gmtw_rescore/bin/python" -X utf8 "$C/b5_build_schemas.py"
for pair in "500:standard:data/gmtw_ro_v0.jsonl" "300:adversarial:data/gmtw_ro_hard.jsonl"; do
  IFS=: read -r sp split inst <<<"$pair"
  N="base_${KEY}_constrained_${split}"; O="$OUT/gmtw/${N}_outputs.jsonl"
  if [ ! -s "$O" ]; then
    (cd "$REPO" && "$E/gpu/bin/python" "$C/b5_generate.py" "$inst" "$OUT/schemas_${split}.json" \
       --model-path "$MODEL" --output "$O") > "OUT/gmtw/N.log" 2>&1
  fi
  if [ ! -f "$OUT/rescored/$N/summary.json" ]; then
    rm -rf "$OUT/rescored/$N"
    (cd "$RS/rescoring" && "$E/gmtw_rescore/bin/python" -X utf8 code/rescore_saved_outputs.py \
       --split "$split" --outputs "$O" --out-dir "$OUT/rescored/$N" --label "$N") >> "$OUT/rescore.log" 2>&1
  fi
done
echo "B5 $KEY DONE"



