#!/usr/bin/env python3
"""
Fast local evaluation for GMTW-Ro using vLLM
"""


import hashlib
import json
import sys
import time
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parent.parent))


from transformers import AutoTokenizer
from rombench.gmtw_ro.worlds.base import Instance




def sha256_text(s):
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()




def tokenizer_fingerprint(tokenizer):
    """Hash of the full vocabulary + special tokens, independent of file layout."""
    vocab = sorted(tokenizer.get_vocab().items(), key=lambda kv: kv[1])
    payload = json.dumps({"vocab": vocab, "special": tokenizer.all_special_tokens},
                         ensure_ascii=False)
    return sha256_text(payload)




def encode_prompt(tokenizer, prompt, template_mode, chat_template=None):
    """Render the prompt and tokenize it ourselves so the model sees exactly one BOS.


    The rendered chat template already contains the BOS token as text
    (`<|begin_of_text|>`, `<bos>`, `<s>`). Passing that string to llm.generate()
    lets vLLM's tokenizer add a second BOS. Here the string is encoded with
    add_special_tokens=False and the token ids go to vLLM, so nothing else is
    added. A BOS is prepended only when the tokenizer normally adds one and the
    rendered text lacks it (e.g. template_mode="none").
    """
    if template_mode == "none":
        rendered = prompt
    else:
        kw = {"chat_template": chat_template} if chat_template else {}
        rendered = tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=False, add_generation_prompt=True, **kw)
    ids = tokenizer.encode(rendered, add_special_tokens=False)
    bos = tokenizer.bos_token_id
    if bos is not None:
        adds_bos = tokenizer.encode("x", add_special_tokens=True)[:1] == [bos]
        if adds_bos and (not ids or ids[0] != bos):
            ids = [bos] + ids
    return rendered, ids




def bos_count(tokenizer, ids):
    bos = tokenizer.bos_token_id
    return None if bos is None else sum(1 for i in ids if i == bos)




def turn_marker_id(tokenizer):
    """The token id the chat template actually ends an assistant turn with.


    Some released checkpoints ship a `generation_config.json` whose
    `eos_token_id` is not the token their own template emits -- the RoGemma2
    releases carry `eos_token_id: 1` (`<eos>`, from pretraining) while their
    template ends a turn with `<end_of_turn>` (107). vLLM stops on the former,
    the model emits the latter, and generation runs past the answer into
    degenerate repetition until max_tokens, cut off mid-JSON. Scored as-is that
    reads as a model unable to close a brace.


    Returns the LAST SPECIAL token of the rendered template, not the last
    token: Gemma renders "...<end_of_turn>\\n", and stopping on that trailing
    newline would truncate every answer at its first line break -- worse than
    the bug being fixed.
    """
    rendered = tokenizer.apply_chat_template(
        [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}],
        tokenize=False)
    ids = tokenizer.encode(rendered, add_special_tokens=False)
    special = set(tokenizer.all_special_ids) | {
        tokenizer.convert_tokens_to_ids(t)
        for t in getattr(tokenizer, "additional_special_tokens", [])}
    marker = [i for i in ids if i in special]
    return marker[-1] if marker else None




def run_vllm_batch(
    instances_file: str,
    output_file: str,
    model_path: str,
    language: str = "ro",
    max_instances: int = None,
    max_tokens: int = 4096,
    batch_size: int = 32,
    align_stop_token: bool = False,
    gpu_memory_utilization: float = 0.9,
    enforce_eager: bool = False,
    revision: str = None,
    template_mode: str = "native",
    template_from: str = None,
    template_from_revision: str = None,
    legacy_text_prompts: bool = False,
    check_bos_only: int = 0,
    seed: int = 0,
    tokenizer_path: str = None,
):
    """
    Run batch evaluation using vLLM (much faster than transformers).


    template_mode: "native" (model's own template), "partner" (chat template
    taken from --template-from), or "none" (raw prompt, BOS only).
    """
    import transformers as _tf
    # Load instances
    instances = []
    with open(instances_file, "r", encoding="utf-8") as f:
        for line in f:
            instances.append(Instance.from_dict(json.loads(line)))


    if max_instances:
        instances = instances[:max_instances]


    print(f"Loaded {len(instances)} instances")
    print(f"Model: {model_path}")
    print(f"Batch size: {batch_size}")


    # Load tokenizer for chat template (auto-detects correct format)
    print("\nLoading tokenizer...")
    tok_src = tokenizer_path or model_path
    tokenizer = AutoTokenizer.from_pretrained(tok_src, revision=revision if not tokenizer_path else None)
    chat_template = None
    if template_mode == "partner":
        if not template_from:
            raise ValueError("--template-mode partner needs --template-from")
        partner = AutoTokenizer.from_pretrained(template_from, revision=template_from_revision)
        chat_template = partner.chat_template
        if chat_template is None:
            raise ValueError(f"{template_from} has no chat template")
    effective_template = chat_template if template_mode == "partner" else (
        None if template_mode == "none" else tokenizer.chat_template)
    print(f"Template mode: {template_mode}; template sha256: {sha256_text(effective_template)[:16]}")


    # Prepare all prompts, tokenized here so vLLM adds nothing (exactly one BOS)
    rendered_prompts, prompt_ids = [], []
    for inst in instances:
        prompt = inst.prompt_ro if language == "ro" else (inst.prompt_de if language == "de" else inst.prompt_en)
        rendered, ids = encode_prompt(tokenizer, prompt, template_mode, chat_template)
        rendered_prompts.append(rendered)
        prompt_ids.append(ids)
    bos_counts = [bos_count(tokenizer, ids) for ids in prompt_ids]
    bad = [i for i, c in enumerate(bos_counts) if c is not None and c != 1]
    print(f"BOS id: {tokenizer.bos_token_id}; prompts with BOS count != 1: {len(bad)}")
    if check_bos_only:
        for i in range(min(check_bos_only, len(prompt_ids))):
            ids = prompt_ids[i]
            print(json.dumps({"instance_id": instances[i].instance_id,
                              "bos_count": bos_counts[i], "first_ids": ids[:8],
                              "first_tokens": tokenizer.convert_ids_to_tokens(ids[:8]),
                              "n_tokens": len(ids)}, ensure_ascii=False))
        if bad:
            raise SystemExit(f"BOS check FAILED on {len(bad)} prompts")
        print("BOS check passed")
        return
    if bad and not legacy_text_prompts:
        raise SystemExit(f"{len(bad)} prompts do not carry exactly one BOS; refusing to run")


    from vllm import LLM, SamplingParams
    try:
        from vllm.inputs import TokensPrompt
    except ImportError:
        from vllm import TokensPrompt
    import vllm as _vllm


    # Load model with vLLM
    print("\nLoading model (this takes a minute)...")
    llm = LLM(
        model=model_path,
        revision=revision,
        tokenizer=tok_src,
        tokenizer_revision=None if tokenizer_path else revision,
        dtype="bfloat16",
        gpu_memory_utilization=gpu_memory_utilization,
        max_model_len=4096,
        enforce_eager=enforce_eager,
        seed=seed,
    )


    stop_ids = None
    if align_stop_token:
        marker = turn_marker_id(tokenizer)
        if marker is None:
            print("  stop token: no special token in the rendered template, "
                  "leaving the model's own eos_token_id in place")
        else:
            stop_ids = [marker]
            print(f"  stop token: also stopping on template turn marker id {marker}")


    sampling_params = SamplingParams(
        temperature=0,
        max_tokens=max_tokens,
        stop_token_ids=stop_ids,
    )


    run_meta = {
        "model": model_path, "revision": revision, "tokenizer": tok_src,
        "tokenizer_sha256": tokenizer_fingerprint(tokenizer),
        "template_mode": template_mode, "template_from": template_from,
        "template_from_revision": template_from_revision,
        "chat_template_sha256": sha256_text(effective_template),
        "prompt_input": "text (legacy)" if legacy_text_prompts else "token_ids",
        "max_tokens": max_tokens, "seed": seed, "dtype": "bfloat16",
        "vllm": _vllm.__version__, "transformers": _tf.__version__,
        "stop_token_ids": stop_ids,
    }


    # Process in batches
    outputs = []
    total_batches = (len(prompt_ids) + batch_size - 1) // batch_size


    start_time = time.time()


    for batch_idx in range(total_batches):
        batch_start = batch_idx * batch_size
        batch_end = min(batch_start + batch_size, len(prompt_ids))
        batch_instances = instances[batch_start:batch_end]
        if legacy_text_prompts:
            batch_prompts = rendered_prompts[batch_start:batch_end]
        else:
            batch_prompts = [TokensPrompt(prompt_token_ids=ids)
                             for ids in prompt_ids[batch_start:batch_end]]


        print(f"[Batch {batch_idx + 1}/{total_batches}] Processing {len(batch_prompts)} prompts...", end=" ", flush=True)


        batch_time = time.time()
        results = llm.generate(batch_prompts, sampling_params)
        batch_elapsed = time.time() - batch_time


        for k, (inst, result) in enumerate(zip(batch_instances, results)):
            text = result.outputs[0].text.strip()
            sent_ids = list(result.prompt_token_ids)
            outputs.append({
                "instance_id": inst.instance_id,
                "output": text,
                "model": model_path,
                "language": language,
                "seed": seed,
                "input_token_ids": sent_ids,
                "input_bos_count": bos_count(tokenizer, sent_ids),
            })


        print(f"✓ ({batch_elapsed:.1f}s, {batch_elapsed/len(batch_prompts):.2f}s/prompt)")


    total_time = time.time() - start_time
    print(f"\n✓ Processed {len(outputs)} instances in {total_time:.1f}s ({total_time/len(outputs):.2f}s/prompt avg)")


    # Save outputs
    with open(output_file, "w", encoding="utf-8") as f:
        for o in outputs:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    Path(str(output_file) + ".meta.json").write_text(
        json.dumps({**run_meta, "n": len(outputs),
                    "bos_count_hist": {str(c): sum(1 for o in outputs if o["input_bos_count"] == c)
                                       for c in {o["input_bos_count"] for o in outputs}}},
                   indent=1), encoding="utf-8")


    print(f"✓ Saved to {output_file}")




if __name__ == "__main__":
    import argparse


    parser = argparse.ArgumentParser(description="Run GMTW-Ro with vLLM (fast)")
    parser.add_argument("instances", help="JSONL file with GMTW instances")
    parser.add_argument("--model-path", required=True, help="HuggingFace model ID")
    parser.add_argument("--output", default="vllm_outputs.jsonl")
    parser.add_argument("--language", choices=["ro", "de", "en"], default="ro")
    parser.add_argument("--max", type=int, help="Max instances to process")
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument(
        "--align-stop-token", action="store_true",
        help="also stop on the token the model's own chat template ends a turn "
             "with, instead of trusting generation_config.json alone. Off by "
             "default so existing runs are unchanged; needed for checkpoints "
             "whose shipped eos_token_id their template never emits")
    parser.add_argument(
        "--gpu-memory-utilization", type=float, default=0.9,
        help="fraction of the card vLLM may reserve (default 0.9, unchanged). "
             "A 9B model in bf16 needs ~18.5GB, so on a 143GB H200 the default "
             "reserves ~129GB it will not use -- lower it on a shared machine")
    parser.add_argument(
        "--enforce-eager", action="store_true",
        help="skip torch.compile and run the model eagerly. Slower, but the "
             "compile path needs Triton to build a CUDA helper with gcc, which "
             "fails without the Python development headers (Python.h). Use "
             "this when python3-dev is not installed and cannot be")


    parser.add_argument("--revision", default=None,
                        help="model commit hash to pin (recorded in the .meta.json)")
    parser.add_argument("--tokenizer-path", default=None,
                        help="load the tokenizer from here (e.g. the base checkpoint for merged models)")
    parser.add_argument("--template-mode", choices=["native", "partner", "none"], default="native")
    parser.add_argument("--template-from", default=None,
                        help="model whose chat template is used with --template-mode partner")
    parser.add_argument("--template-from-revision", default=None)
    parser.add_argument("--legacy-text-prompts", action="store_true",
                        help="old behaviour: pass rendered text to vLLM (may add a second BOS). "
                             "Only for reproducing pre-fix runs")
    parser.add_argument("--check-bos", type=int, default=0, metavar="N",
                        help="render + tokenize only, print N prompts' BOS diagnostics, no GPU")
    parser.add_argument("--seed", type=int, default=0)


    args = parser.parse_args()


    run_vllm_batch(
        args.instances,
        args.output,
        args.model_path,
        args.language,
        args.max,
        args.max_tokens,
        args.batch_size,
        args.align_stop_token,
        args.gpu_memory_utilization,
        args.enforce_eager,
        revision=args.revision,
        template_mode=args.template_mode,
        template_from=args.template_from,
        template_from_revision=args.template_from_revision,
        legacy_text_prompts=args.legacy_text_prompts,
        check_bos_only=args.check_bos,
        seed=args.seed,
        tokenizer_path=args.tokenizer_path,
    )



