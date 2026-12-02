#!/usr/bin/env python3
"""B5 step 2 (gpu env): GMTW-Ro with JSON-schema-guided decoding, no training.


Same prompts, BOS fix (token-id prompts), greedy, bf16, stop alignment as the free runs;
the only change is vLLM structured outputs (xgrammar backend) with the per-instance schema
from b5_build_schemas.py. The whole response is constrained to the JSON object, so the
explanation channel is suppressed -- the corrected J does not score explanations, but this
must be stated when comparing with free generation.


  python b5_generate.py <instances.jsonl> <schemas.json> --model-path M --output O
"""
import argparse
import json
import pathlib
import sys


REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO))




def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("instances"); ap.add_argument("schemas")
    ap.add_argument("--model-path", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--max", type=int, default=None)
    args = ap.parse_args()


    from transformers import AutoTokenizer
    import run_vllm_batch as rvb
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    from vllm.sampling_params import StructuredOutputsParams
    import vllm


    rows = [json.loads(l) for l in open(args.instances, encoding="utf-8")]
    if args.max:
        rows = rows[:args.max]
    schemas = json.loads(pathlib.Path(args.schemas).read_text(encoding="utf-8"))
    tok = AutoTokenizer.from_pretrained(args.model_path)
    ids = [rvb.encode_prompt(tok, r["prompt_ro"], "native")[1] for r in rows]
    assert all(rvb.bos_count(tok, x) in (None, 1) for x in ids), "BOS check failed"
    marker = rvb.turn_marker_id(tok)
    llm = LLM(model=args.model_path, dtype="bfloat16", gpu_memory_utilization=0.85,
              max_model_len=4096, seed=0)
    params = [SamplingParams(temperature=0.0, max_tokens=args.max_tokens,
                             stop_token_ids=[marker] if marker is not None else None,
                             structured_outputs=StructuredOutputsParams(json=schemas[r["instance_id"]]))
              for r in rows]
    outs = llm.generate([TokensPrompt(prompt_token_ids=x) for x in ids], params)
    with open(args.output, "w", encoding="utf-8") as f:
        for r, o, x in zip(rows, outs, ids):
            f.write(json.dumps({"instance_id": r["instance_id"], "output": o.outputs[0].text.strip(),
                                "model": args.model_path, "language": "ro", "seed": 0,
                                "input_token_ids": x, "input_bos_count": rvb.bos_count(tok, x)},
                               ensure_ascii=False) + "\n")
    pathlib.Path(args.output + ".meta.json").write_text(json.dumps({
        "model": args.model_path, "decoding": "greedy + vLLM structured_outputs json (xgrammar)",
        "schema_file": args.schemas, "chat_template_sha256": rvb.sha256_text(tok.chat_template),
        "tokenizer_sha256": rvb.tokenizer_fingerprint(tok), "vllm": vllm.__version__,
        "max_tokens": args.max_tokens, "n": len(rows)}, indent=1), encoding="utf-8")




if __name__ == "__main__":
    main()



