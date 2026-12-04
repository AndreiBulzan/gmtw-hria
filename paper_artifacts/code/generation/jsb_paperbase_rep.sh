#!/usr/bin/env bash
# JSB on the paper's table-63 prompts (explanation first), BOS fix, stop-aligned, for one
# repaired seed -> pairs with base_<key>_paperbase_aligned from jsb_paperbase.sh.
#   GPU=2 bash jsb_paperbase_rep.sh <key> <seed>
set -euo pipefail
: "${GPU:?}"
KEY="$1"; SEED="$2"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"; C="$REPO/results/followup/code"
E=/data/workspace/bmorariu/followup_envs; STORE=/mnt/DE01/Groundtruth/bmorariu
export CUDA_VISIBLE_DEVICES="$GPU" HF_HOME=/tmp/bm_hf_home VLLM_USE_FLASHINFER_SAMPLER=0 TOKENIZERS_PARALLELISM=false
export VLLM_CACHE_ROOT=/tmp/bm_vllm_cache TRITON_CACHE_DIR=/tmp/bm_triton_cache
BASE=$(grep -oP "^  ${KEY}\)\s+CFG=\S+\s+BASE=\\\$M/\K[^ ;]+" "$C/chain.sh")
TOK="$STORE/models/$BASE"
[ -f "$TOK/MANIFEST.json" ] || { echo "no base for $KEY ($BASE)" >&2; exit 1; }
N="${KEY}_4kv2_s${SEED}_paperbase_aligned"; OUT="$REPO/results/followup/JSB/paperbase"
[ -f "$OUT/$N.meta.json" ] && { echo "have $N"; exit 0; }
(cd "$REPO" && "$E/gpu/bin/python" "$C/jsb_eval.py" --model-path "$STORE/merged_models/${KEY}_4kv2_s${SEED}" \
   --tokenizer-path "$TOK" --name "$N" --out "$OUT" --prompt-set paperbase --align-stop-token) > "$OUT/$N.log" 2>&1
echo "$N DONE"



