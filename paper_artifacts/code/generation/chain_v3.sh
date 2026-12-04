#!/usr/bin/env bash
# One model's evaluation chain, resumable step by step.
#
#   GPU=1 bash chain.sh <key> <seed|base> <step> [step...]
#   steps: train   LoRA repair (identical recipe), check adapter, merge   (seed only)
#          gmtw    GMTW-Ro standard 500 + adversarial 300 (RO), BOS fix, stop-aligned, scored
#          jsb     JSONSchemaBench 1,804 (BOS fix, stop-aligned), 2048 tokens
#          acad_raw / acad_chat   OpenLLM-Ro academic ladder, LIMIT 2000
# Keys: the 8 adapted checkpoints (outputs under B_repair/) and the 6 B3 parents p-* (B3/).
set -euo pipefail
: "${GPU:?set GPU}"
KEY="$1"; SEED="$2"; shift 2
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
RS="$REPO/repair_study"; C="$REPO/results/followup/code"
E=/data/workspace/bmorariu/followup_envs
STORE=/mnt/DE01/Groundtruth/bmorariu; M="$STORE/models"
export CUDA_VISIBLE_DEVICES="$GPU" HF_HOME=/tmp/bm_hf_home VLLM_USE_FLASHINFER_SAMPLER=0
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True TOKENIZERS_PARALLELISM=false


ATTN=default; SET=B_repair
case "$KEY" in
  rollama31-dpo) CFG=lora_rollama31_8b_v2.yaml;        BASE=$M/OpenLLM-Ro__RoLlama3.1-8b-Instruct-DPO-2025-04-23@2257eac4e5089508568ce5e7a720c819f86b59db ;;
  rogemma2-dpo)  CFG=lora_rogemma2_9b_v2.yaml;         BASE=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-DPO-2025-04-23@c6045617d4b8c315588ff19f8e5e5ed70e37b4f0; ATTN=eager ;;
  rogemma2-sft)  CFG=lora_rogemma2_9b_sft_v2.yaml;     BASE=$M/OpenLLM-Ro__RoGemma2-9b-Instruct-2025-04-23@7236b92997983de8d8225ab59f5e7425e79bde0c; ATTN=eager ;;
  rollama3-dpo)  CFG=lora_rollama3_8b_v2.yaml;         BASE=$M/OpenLLM-Ro__RoLlama3-8b-Instruct-DPO-2025-04-23@466399be2655c03a2e0da485a50b00e00db73048 ;;
  romistral-dpo) CFG=lora_romistral_7b_v2.yaml;        BASE=$M/OpenLLM-Ro__RoMistral-7b-Instruct-DPO-2025-04-23@a4149942a6c450d895adaf2f5c1056b2678d1104 ;;
  romistral-sft) CFG=lora_romistral_7b_sft_v2.yaml;    BASE=$M/OpenLLM-Ro__RoMistral-7b-Instruct-2025-04-23@2792fc0278e4b46fe5518614222a70c2ea2a3bf2 ;;
  rollama2-sft)  CFG=lora_rollama2_7b_undated_v2.yaml; BASE=$M/OpenLLM-Ro__RoLlama2-7b-Instruct@a65d9b4afac440b13a28572641ff632cec425584 ;;
  rogemma-dpo)   CFG=lora_rogemma_7b_v2.yaml;          BASE=$M/OpenLLM-Ro__RoGemma-7b-Instruct-DPO@de304fdd261f0c329f7d86eb56ab3a99f3b7c778 ;;
  p-llama31-it)  CFG=lora_rollama31_8b_v2.yaml;        BASE=$M/meta-llama__Llama-3.1-8B-Instruct@0e9e39f249a16976918f6564b8830bc894c89659; SET=B3 ;;
  p-llama3-it)   CFG=lora_rollama3_8b_v2.yaml;         BASE=$M/meta-llama__Meta-Llama-3-8B-Instruct@8afb486c1db24fe5011ec46dfbe5b5dccdb575c2; SET=B3 ;;
  p-mistral-it)  CFG=lora_romistral_7b_v2.yaml;        BASE=$M/mistralai__Mistral-7B-Instruct-v0.3@c170c708c41dac9275d15a8fff4eca08d52bab71; SET=B3 ;;
  p-gemma2-it)   CFG=lora_rogemma2_9b_v2.yaml;         BASE=$M/google__gemma-2-9b-it@11c9b309abf73637e4b6f9a3fa1e92e615547819; ATTN=eager; SET=B3 ;;
  p-gemma7-it)   CFG=lora_rogemma_7b_v2.yaml;          BASE=$M/google__gemma-7b-it@9c5798d27f588501ce1e108079d2a19e4c3a2353; SET=B3 ;;
  p-llama2-chat) CFG=lora_rollama2_7b_undated_v2.yaml; BASE=$M/meta-llama__Llama-2-7b-chat-hf@f5db02db724555f92da89c216ac04704f23d4590; SET=B3 ;;
  # paper-1 additions (2026-11-08)
  rogemma3-4b)   CFG=lora_rogemma_7b_v2.yaml;          BASE=$(ls -d $M/OpenLLM-Ro__RoGemma3-4B-Instruct@49cc5bf3d217* 2>/dev/null | head -1); SET=P1 ;;
  p-gemma3-it)   CFG=lora_rogemma_7b_v2.yaml;          BASE=$(ls -d $M/google__gemma-3-4b-it@093f9f388b31* 2>/dev/null | head -1); SET=P1 ;;
  p-qwen25-it)   CFG=lora_rollama31_8b_v2.yaml;        BASE=$(ls -d $M/Qwen__Qwen2.5-7B-Instruct@a09a35458c70* 2>/dev/null | head -1); SET=P1 ;;
  p-olmo2-it)    CFG=lora_rollama31_8b_v2.yaml;        BASE=$(ls -d $M/allenai__OLMo-2-1124-7B-Instruct@470b1fba1ae0* 2>/dev/null | head -1); SET=P1 ;;
  p-granite31-it) CFG=lora_rollama31_8b_v2.yaml;       BASE=$(ls -d $M/ibm-granite__granite-3.1-8b-instruct@4009206d5fc9* 2>/dev/null | head -1); SET=P1 ;;
  p-nemo-it)     CFG=lora_rogemma_7b_v2.yaml;          BASE=$(ls -d $M/mistralai__Mistral-Nemo-Instruct-2407@04d8a90549d2* 2>/dev/null | head -1); SET=P1 ;;
  *) echo "unknown key $KEY" >&2; exit 1 ;;
esac
[ -f "$BASE/MANIFEST.json" ] || { echo "base not downloaded: $BASE" >&2; exit 1; }
# Training variant (default: the paper's recipe). Changes data, LoRA config, trainer and output set.
VARIANT="${VARIANT:-4kv2}"
MIX="$RS/corpus/train_mix_4k_v2.jsonl"; VAL="$RS/corpus/train_mix_4k_v2.val.jsonl"
CFGPATH="$RS/configs/$CFG"; TRAINER="$RS/configs/train_lora.py"
case "$VARIANT" in
  4kv2) ;;
  generic) SET=B4; MIX="$REPO/results/followup/B4/corpus/generic_mix_4k.jsonl"; VAL="${MIX%.jsonl}.val.jsonl" ;;
  replayraw10|replayraw25) SET=B6; MIX="$REPO/results/followup/B6/corpus/train_mix_${VARIANT}.jsonl"
                           TRAINER="$C/train_lora_mixed.py" ;;
  r4|r8|attnonly) SET=B6; CFGPATH="$REPO/results/followup/B6/configs/${KEY}_${VARIANT}.yaml" ;;
  b7) SET=B7; MIX="$REPO/results/followup/B7/corpus/train_mix_b7.jsonl" ;;
  lr*) SET=P1lr; CFGPATH="$REPO/results/followup/P1/configs/${KEY}_${VARIANT}.yaml"
       [ -f "$CFGPATH" ] || { echo "missing $CFGPATH" >&2; exit 1; } ;;
  *) echo "unknown VARIANT $VARIANT" >&2; exit 1 ;;
esac
[ -n "${OUTSET:-}" ] && SET="$OUTSET"
# chain_v3 (2026-11-15): RoPE-config re-evaluation. Outputs go to RoPEfix/<set>; merged models are
# evaluated through hard-linked copies carrying the base config.json (see RoPEfix/README.md).
SET="RoPEfix/$SET"
# Gemma-3 checkpoints wrap the decoder (model.language_model.layers.*): extended target regex.
case "$KEY" in rogemma3-4b|p-gemma3-it) [ "$TRAINER" = "$RS/configs/train_lora.py" ] && TRAINER="$C/train_lora_ext.py" ;; esac
OUT="$REPO/results/followup/$SET"; mkdir -p "$OUT/train_logs" "$OUT/gmtw" "$OUT/rescored" "$OUT/jsb"
if [ "$SEED" = "base" ]; then NAME="base_${KEY}"; MODEL="$BASE"
else NAME="${KEY}_${VARIANT}_s${SEED}"; MODEL="$STORE/merged_models/$NAME"; ADIR="$STORE/adapters/$NAME"; fi
fixcfg() {  # fixcfg <merged_dir> <fixed_dir>: hard links (DataLake mangles absolute symlinks) + base config.json
  local src="$1" dst="$2" f
  mkdir -p "$dst"
  for f in "$src"/*; do [ "$(basename "$f")" = config.json ] || { rm -f "$dst/$(basename "$f")"; ln "$f" "$dst/$(basename "$f")"; }; done
  cp -f "$BASE/config.json" "$dst/config.json"
}
if [ "$SEED" != "base" ]; then
  [ -f "$MODEL/config.json" ] || { echo "merged model missing: $MODEL" >&2; exit 1; }
  FIXED="$STORE/followup_runs/RoPEfix/models/$NAME"; fixcfg "$MODEL" "$FIXED"; MODEL="$FIXED"
fi
log() { echo "[$(date -Is)] $NAME $*"; }


copy_aux() {  # multimodal checkpoints (Gemma-3) need the processor configs next to merged weights
  local src="$1" dst="$2" f
  for f in processor_config.json preprocessor_config.json chat_template.json chat_template.jinja; do
    [ -f "$src/$f" ] && [ ! -f "$dst/$f" ] && cp "$src/$f" "$dst/$f"
  done; return 0
}
gmtw_eval() {  # gmtw_eval <model_dir> <name>
  local mdl="$1" nm="$2"
  for pair in "500:standard:data/gmtw_ro_v0.jsonl" "300:adversarial:data/gmtw_ro_hard.jsonl"; do
    IFS=: read -r sp split inst <<<"$pair"
    O="$OUT/gmtw/${nm}_${sp}_outputs.jsonl"
    if [ ! -s "$O" ]; then
      log "gmtw $split ($nm)"
      (cd "$REPO" && "$E/gpu/bin/python" scripts/run_vllm_batch.py "$inst" --model-path "$mdl" \
         --tokenizer-path "$BASE" --output "$O" --max-tokens 4096 --align-stop-token \
         --gpu-memory-utilization 0.85 --seed 0) > "$OUT/gmtw/${nm}_${sp}.log" 2>&1
    fi
    if [ ! -f "$OUT/rescored/${nm}_${split}/summary.json" ]; then
      rm -rf "$OUT/rescored/${nm}_${split}"
      (cd "$RS/rescoring" && "$E/gmtw_rescore/bin/python" -X utf8 code/rescore_saved_outputs.py \
         --split "$split" --outputs "$O" --out-dir "$OUT/rescored/${nm}_${split}" \
         --label "$nm $split") >> "$OUT/rescore.log" 2>&1
    fi
  done
}


proxy_eval() {  # proxy_eval <model_dir> <name>: MMLU + GSM8k 5-shot, LIMIT 2000 (the dose-curve proxy)
  local mdl="$1" nm="$2"
  local A=""; [ "$ATTN" = "eager" ] && A=eager
  log "proxy ($nm)"
  ( export PATH="$E/rollm/bin:$PATH" HF_DATASETS_CACHE=/tmp/bm_hf_home/datasets
    ROLLM="$E/lm-evaluation-harness" OUTDIR="$STORE/followup_runs/$SET" LIMIT=2000 BATCH=16 \
    RUNGS=5 TASKS=_ro_mmlu,_ro_gsm8k CHAT=0 ATTN="$A" TOKENIZER="$BASE" \
    bash "$RS/retention/run_rollm_eval.sh" "$mdl" "${nm}_proxy_lim" ) > "$STORE/followup_runs/$SET/stdout_${nm}_proxy_lim.log" 2>&1
  mkdir -p "$OUT/academic/${nm}_proxy_lim"
  (cd "$STORE/followup_runs/$SET/${nm}_proxy_lim" && find . -name "results_*.json" -o -name "provenance_*.txt" \
     | while read -r f; do mkdir -p "$OUT/academic/${nm}_proxy_lim/$(dirname "$f")"; cp -f "$f" "$OUT/academic/${nm}_proxy_lim/$f"; done)
  [ -n "$(find "$STORE/followup_runs/$SET/${nm}_proxy_lim" -name 'results_*.json')" ]
}
mkdir -p "$STORE/followup_runs/$SET"


for STEP in "$@"; do
  case "$STEP" in train|gmtw|jsb|ppl) echo "chain_v3 is harness-only; refusing $STEP" >&2; exit 1 ;; esac
  case "$STEP" in
  train)
    [ "$SEED" = "base" ] && continue
    if [ ! -f "$ADIR/final/adapter_config.json" ]; then
      log train
      (cd "$RS" && "$E/train/bin/python" "$TRAINER" --config "$CFGPATH" \
         --data "$MIX" --val-data "$VAL" \
         --output "$ADIR" --run-name "$NAME" --seed "$SEED" --base-model "$BASE") \
         > "$OUT/train_logs/$NAME.log" 2>&1
    fi
    "$E/train/bin/python" - "$ADIR/final" "$OUT/train_logs/${NAME}.adapter.json" <<'PY'
import hashlib, json, pathlib, sys
d = pathlib.Path(sys.argv[1]); cfg = json.loads((d / "adapter_config.json").read_text())
assert cfg.get("target_modules"), "adapter targets nothing"
w = d / "adapter_model.safetensors"
pathlib.Path(sys.argv[2]).write_text(json.dumps({"target_modules": cfg["target_modules"], "r": cfg.get("r"),
    "lora_alpha": cfg.get("lora_alpha"), "adapter_sha256": hashlib.sha256(w.read_bytes()).hexdigest()}, indent=1))
PY
    if [ ! -f "$MODEL/config.json" ]; then
      log merge
      "$E/train/bin/python" "$RS/code/datagen/scripts/merge_lora.py" "$BASE" "$ADIR/final" "$MODEL" \
        >> "$OUT/train_logs/$NAME.log" 2>&1
    fi
    copy_aux "$BASE" "$MODEL" ;;
  gmtw) gmtw_eval "$MODEL" "$NAME" ;;
  proxy) proxy_eval "$MODEL" "$NAME" ;;
  ckpt)
    # B6 checkpoint curve, proxy only (GMTW unaffected by the RoPE issue): merge (temporary) + base config.
    for CK in 50 100 150 200 250 300 350 400 450 500; do
      CN="${NAME}_step${CK}"
      if [ -n "$(find "$STORE/followup_runs/$SET/${CN}_proxy_lim" -name 'results_*.json' 2>/dev/null)" ]; then continue; fi
      CM="$STORE/merged_models/tmp_ropefix_$CN"
      if [ ! -f "$CM/config.json" ]; then
        log "merge checkpoint-$CK"
        "$E/train/bin/python" "$RS/code/datagen/scripts/merge_lora.py" "$BASE" "$STORE/adapters/${KEY}_${VARIANT}_s${SEED}/checkpoint-$CK" "$CM" \
          >> "$OUT/train_logs/${CN}_merge.log" 2>&1
      fi
      copy_aux "$BASE" "$CM"; cp -f "$BASE/config.json" "$CM/config.json"
      proxy_eval "$CM" "$CN"
      rm -rf "$CM"
    done ;;
  ppl)
    # Mechanism probe: bits-per-byte on held-out Romanian and English web text (no training).
    if [ ! -f "$REPO/results/followup/P1/ppl/${NAME}.json" ]; then
      log ppl
      mkdir -p "$REPO/results/followup/P1/ppl"
      (cd "$REPO" && "$E/gpu/bin/python" "$C/ppl_eval.py" --model-path "$MODEL" --tokenizer-path "$BASE" \
         --name "$NAME" --out "$REPO/results/followup/P1/ppl") > "$REPO/results/followup/P1/ppl/${NAME}.log" 2>&1
    fi ;;
  ifeval)
    # B8: IFEval (English, harness leaderboard_ifeval, chat template, 0-shot), all 541 prompts.
    log ifeval
    A=""; [ "$ATTN" = "eager" ] && A=",attn_implementation=eager"
    IN="${NAME}_ifeval"; R="$STORE/followup_runs/RoPEfix/B8/$IN"; mkdir -p "$R" "$REPO/results/followup/RoPEfix/B8/runs/$IN"
    if [ -z "$(find "$R" -name 'results_*.json' 2>/dev/null)" ]; then
      ( export PATH="$E/rollm/bin:$PATH" HF_DATASETS_CACHE=/tmp/bm_hf_home/datasets TORCHDYNAMO_DISABLE=1 NLTK_DATA=$E/nltk_data
        cd "$E/lm-evaluation-harness" && python -m lm_eval --model hf \
          --model_args "pretrained=$MODEL,dtype=bfloat16,tokenizer=$BASE$A" \
          --tasks leaderboard_ifeval --apply_chat_template --batch_size 16 --device cuda:0 \
          --seed 1234 --output_path "$R" --log_samples ) > "$R/log.txt" 2>&1
    fi
    (cd "$R" && find . -name "results_*.json" | while read -r f; do cp -f "$f" "$REPO/results/followup/RoPEfix/B8/runs/$IN/"; done)
    cp -f "$R/log.txt" "$REPO/results/followup/RoPEfix/B8/runs/$IN/" 2>/dev/null || true
    [ -n "$(find "$R" -name 'results_*.json')" ] ;;
  jsb)
    if [ ! -f "$OUT/jsb/${NAME}.meta.json" ]; then
      log jsb
      (cd "$REPO" && "$E/gpu/bin/python" "$C/jsb_eval.py" --model-path "$MODEL" --tokenizer-path "$BASE" \
         --name "$NAME" --out "$OUT/jsb" --align-stop-token) > "$OUT/jsb/${NAME}.log" 2>&1
    fi ;;
  acad_raw|acad_chat)
    ch=0; tag=raw; [ "$STEP" = "acad_chat" ] && { ch=1; tag=chat; }
    log "$STEP"
    RUNS="$STORE/followup_runs/$SET" DEST="$OUT/academic" GPU="$GPU" \
      bash "$C/academic_one.sh" "${NAME}_${tag}_lim" "$MODEL" "$ch" "$ATTN" "$BASE" ;;
  *) echo "unknown step $STEP" >&2; exit 1 ;;
  esac
done
log DONE "$@"



