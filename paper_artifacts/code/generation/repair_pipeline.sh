#!/usr/bin/env bash
# Retrain one repaired checkpoint (or regenerate a base one) end to end, on one GPU.
#
#   GPU=3 bash results/followup/code/repair_pipeline.sh <key> <seed|base>
#
# Steps (each skipped when its output exists, so a kill resumes):
#   train   repair_study/configs/train_lora.py, the family's *_v2.yaml, corpus
#           train_mix_4k_v2(.val).jsonl, --seed, base = pinned local checkpoint
#   check   adapter targets > 0, sha256 recorded
#   merge   code/datagen/scripts/merge_lora.py  (bf16, merge_and_unload)
#   eos     align generation_config eos with the template turn marker (as run_family.sh)
#   gmtw    scripts/run_vllm_batch.py (BOS fix: token ids) on the 500 standard and 300
#           adversarial worlds, --align-stop-token on BOTH arms, greedy, bf16, 4096 tokens
#   score   corrected evaluator, retained 438 / 240 cohorts
# Weights/adapters -> $STORE (DataLake). Generations + scores -> results/followup/B_repair.
set -euo pipefail
: "${GPU:?set GPU}"
KEY="$1"; SEED="$2"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
RS="$REPO/repair_study"
E=/data/workspace/bmorariu/followup_envs
STORE="${STORE:-/mnt/DE01/Groundtruth/bmorariu}"
M="$STORE/models"
OUT="$REPO/results/followup/B_repair"
export CUDA_VISIBLE_DEVICES="$GPU" HF_HOME=/tmp/bm_hf_home VLLM_USE_FLASHINFER_SAMPLER=0
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True TOKENIZERS_PARALLELISM=false


case "$KEY" in
  rollama31-dpo) CFG=lora_rollama31_8b_v2.yaml;        BASE=$M/OpenLLM-Ro__RoLlama3.1-8b-Instruct-DPO-2025-04-23@2257eac4e5089508568ce5e7a720c819f86b59db ;;
  rogemma2-dpo)  CFG=lora_rogemma2_9b_v2.yaml;         BASE=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-DPO-2025-04-23@c6045617d4b8c315588ff19f8e5e5ed70e37b4f0 ;;
  rogemma2-sft)  CFG=lora_rogemma2_9b_sft_v2.yaml;     BASE=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-2025-04-23@7236b92997983de8d8225ab59f5e7425e79bde0c ;;
  rollama3-dpo)  CFG=lora_rollama3_8b_v2.yaml;         BASE=$M/OpenLLM-Ro__RoLlama3-8b-Instruct-DPO-2025-04-23@466399be2655c03a2e0da485a50b00e00db73048 ;;
  romistral-dpo) CFG=lora_romistral_7b_v2.yaml;        BASE=$M/OpenLLM-Ro__RoMistral-7b-Instruct-DPO-2025-04-23@a4149942a6c450d895adaf2f5c1056b2678d1104 ;;
  romistral-sft) CFG=lora_romistral_7b_sft_v2.yaml;    BASE=$M/OpenLLM-Ro__RoMistral-7b-Instruct-2025-04-23@2792fc0278e4b46fe5518614222a70c2ea2a3bf2 ;;
  rollama2-sft)  CFG=lora_rollama2_7b_undated_v2.yaml; BASE=$M/OpenLLM-Ro__RoLlama2-7b-Instruct@a65d9b4afac440b13a28572641ff632cec425584 ;;
  rogemma-dpo)   CFG=lora_rogemma_7b_v2.yaml;          BASE=$M/OpenLLM-Ro__RoGemma-7b-Instruct-DPO@de304fdd261f0c329f7d86eb56ab3a99f3b7c778 ;;
  *) echo "unknown key $KEY" >&2; exit 1 ;;
esac
[ -f "$BASE/MANIFEST.json" ] || { echo "base not downloaded: $BASE" >&2; exit 1; }


if [ "$SEED" = "base" ]; then
  NAME="base_${KEY}"; MODEL="$BASE"
else
  NAME="${KEY}_4kv2_s${SEED}"
  ADIR="$STORE/adapters/$NAME"; MODEL="$STORE/merged_models/$NAME"
  mkdir -p "$STORE/adapters" "$STORE/merged_models" "$OUT/train_logs"
  if [ ! -f "$ADIR/final/adapter_config.json" ]; then
    echo "[$(date -Is)] $NAME train"
    (cd "$RS" && "$E/train/bin/python" configs/train_lora.py --config "configs/$CFG" \
       --data corpus/train_mix_4k_v2.jsonl --val-data corpus/train_mix_4k_v2.val.jsonl \
       --output "$ADIR" --run-name "$NAME" --seed "$SEED" --base-model "$BASE") \
       > "$OUT/train_logs/$NAME.log" 2>&1
  fi
  "$E/train/bin/python" - "$ADIR/final" "$OUT/train_logs/${NAME}.adapter.json" <<'PY'
import hashlib, json, pathlib, sys
d = pathlib.Path(sys.argv[1]); cfg = json.loads((d / "adapter_config.json").read_text())
t = cfg.get("target_modules"); assert t, "adapter targets nothing"
w = d / "adapter_model.safetensors"
rec = {"target_modules": t, "r": cfg.get("r"), "lora_alpha": cfg.get("lora_alpha"),
       "adapter_sha256": hashlib.sha256(w.read_bytes()).hexdigest(), "bytes": w.stat().st_size}
pathlib.Path(sys.argv[2]).write_text(json.dumps(rec, indent=1)); print("  adapter", rec["adapter_sha256"][:16])
PY
  if [ ! -f "$MODEL/config.json" ]; then
    echo "[$(date -Is)] $NAME merge"
    "$E/train/bin/python" "$RS/code/datagen/scripts/merge_lora.py" "$BASE" "$ADIR/final" "$MODEL" \
      >> "$OUT/train_logs/$NAME.log" 2>&1
  fi
fi


mkdir -p "$OUT/gmtw" "$OUT/rescored"
for pair in "500:standard:data/gmtw_ro_v0.jsonl" "300:adversarial:data/gmtw_ro_hard.jsonl"; do
  IFS=: read -r sp split inst <<<"$pair"
  O="$OUT/gmtw/${NAME}_${sp}_outputs.jsonl"
  if [ ! -s "$O" ]; then
    echo "[$(date -Is)] $NAME gmtw $split"
    (cd "$REPO" && "$E/gpu/bin/python" scripts/run_vllm_batch.py "$inst" --model-path "$MODEL" \
       --tokenizer-path "$BASE" --output "$O" --max-tokens 4096 --align-stop-token \
       --gpu-memory-utilization 0.85 --seed 0) > "$OUT/gmtw/${NAME}_${sp}.log" 2>&1
  fi
  if [ ! -f "$OUT/rescored/${NAME}_${split}/summary.json" ]; then
    rm -rf "$OUT/rescored/${NAME}_${split}"
    (cd "$RS/rescoring" && "$E/gmtw_rescore/bin/python" -X utf8 code/rescore_saved_outputs.py \
       --split "$split" --outputs "$O" --out-dir "$OUT/rescored/${NAME}_${split}" \
       --label "$NAME $split") >> "$OUT/rescore.log" 2>&1
  fi
done
echo "[$(date -Is)] $NAME DONE"



