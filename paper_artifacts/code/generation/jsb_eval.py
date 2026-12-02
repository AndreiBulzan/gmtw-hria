#!/usr/bin/env python3
"""JSONSchemaBench (1,804-schema English split) with the BOS fix.


Reuses holdout_eval.py unchanged for everything except generation: the same
prompts (same phrasing seed), the same trivial-satisfiability cache and the same
score_one gate (incl. the prose-then-JSON retry). Generation differs only in
  - prompts are rendered and tokenized here (add_special_tokens=False) and sent
    as token ids, so exactly one BOS (run_vllm_batch.encode_prompt);
  - optional --align-stop-token, as for GMTW, on both arms.
Writes <name>_pass.jsonl / <name>_fail.jsonl (holdout_eval format) plus
<name>.meta.json with versions, hashes and the BOS histogram.


  python jsb_eval.py --model-path M [--tokenizer-path T] --name N --out DIR
"""
from __future__ import annotations


import argparse
import json
import pathlib
import sys


# A model output can contain a huge integer literal (seen: 6,111 digits, OLMo-2 generic s0); Python's
# default 4,300-digit guard makes json.loads raise inside the unchanged gate. The gate's verdict
# (parse/validate) is what we score, so lift the guard instead of crashing the run.
sys.set_int_max_str_digits(0)


REPO = pathlib.Path(__file__).resolve().parents[3]
RS = REPO / "repair_study"
sys.path.insert(0, str(RS / "code"))
sys.path.insert(0, str(RS / "code/datagen/analysis"))
sys.path.insert(0, str(REPO / "scripts"))
import holdout_eval as he  # noqa: E402
from datagen.core.common import load_templates  # noqa: E402




def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-path", required=True)
    ap.add_argument("--tokenizer-path", default=None)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--align-stop-token", action="store_true")
    ap.add_argument("--max", type=int, default=None)
    ap.add_argument("--gpu-memory-utilization", type=float, default=0.85)
    ap.add_argument("--prompt-set", choices=["perseed", "paperbase"], default="perseed",
                    help="perseed: holdout_eval phrasings (seed 20240617, ro-so templates) = the prompts of "
                         "the paper's per-seed runs (table 66); paperbase: replay the exact prompts stored in "
                         "the paper's base/merged runs (table 63), which used another template file")
    args = ap.parse_args()


    from transformers import AutoTokenizer
    import run_vllm_batch as rvb


    split = RS / "eval/jsonschemabench/test_split.jsonl"
    records = [json.loads(l) for l in open(split, encoding="utf-8") if l.strip()]
    if args.max:
        records = records[:args.max]
    trivial = he.trivially_satisfiable(
        records, split.with_name(split.stem + "_trivially_satisfiable.json"))
    templates = load_templates(RS / "code/ro-so/templates/instructions_en.txt")
    prompts = he.build_prompts(records, templates, 20240617)
    if args.prompt_set == "paperbase":
        stored = {}
        for suf in ("_pass.jsonl", "_fail.jsonl"):
            for line in open(RS / f"scores/english_schema/base_RoLlama3.1-8B-DPO{suf}", encoding="utf-8"):
                r = json.loads(line)
                stored[r["id"]] = r["instruction"]
        prompts = [stored[r["id"]] for r in records]


    tok_src = args.tokenizer_path or args.model_path
    tok = AutoTokenizer.from_pretrained(tok_src)
    ids = [rvb.encode_prompt(tok, p, "native")[1] for p in prompts]
    bos = [rvb.bos_count(tok, x) for x in ids]
    bad = sum(1 for c in bos if c is not None and c != 1)
    if bad:
        sys.exit(f"{bad} prompts do not carry exactly one BOS")


    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    import vllm
    import transformers
    stop_ids = None
    if args.align_stop_token:
        m = rvb.turn_marker_id(tok)
        stop_ids = [m] if m is not None else None
    llm = LLM(model=args.model_path, tokenizer=tok_src, dtype="bfloat16",
              gpu_memory_utilization=args.gpu_memory_utilization, seed=0)
    outs = llm.generate([TokensPrompt(prompt_token_ids=x) for x in ids],
                        SamplingParams(temperature=0.0, max_tokens=args.max_tokens,
                                       stop_token_ids=stop_ids))
    texts = [o.outputs[0].text for o in outs]
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    he.score_one(args.name, texts, records, prompts, trivial, out)
    (out / f"{args.name}.meta.json").write_text(json.dumps({
        "model": args.model_path, "tokenizer": tok_src,
        "tokenizer_sha256": rvb.tokenizer_fingerprint(tok),
        "chat_template_sha256": rvb.sha256_text(tok.chat_template),
        "n": len(records), "bos_count_hist": {str(c): bos.count(c) for c in set(bos)},
        "prompt_set": args.prompt_set,
        "max_tokens": args.max_tokens, "stop_token_ids": stop_ids, "greedy": True,
        "prompt_input": "token_ids", "vllm": vllm.__version__,
        "transformers": transformers.__version__}, indent=1), encoding="utf-8")




if __name__ == "__main__":
    main()



