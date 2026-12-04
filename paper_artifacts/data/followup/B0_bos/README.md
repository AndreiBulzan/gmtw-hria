# B0 — BOS verification for the run_vllm_batch.py fix


Command: `HF_HOME=/tmp/bm_hf_home /data/workspace/bmorariu/followup_envs/gpu/bin/python results/followup/code/b0_bos_check.py`


Provenance: repo commit d97915db753bb63485a9b46c441afb53342f470f + uncommitted fix in
`scripts/run_vllm_batch.py`; host de01-dlgpu03, CPU only (tokenizers only); env `gpu`
(Python 3.12, transformers 5.20.2, vLLM 0.24.0+cu129, torch 2.11.0+cu129). Models pinned by
commit (`B0_tokenizer_hashes.csv`: commit, BOS token/id, tokenizer sha256 over vocab +
special tokens, chat-template sha256). Prompts: first 5 of `data/gmtw_ro_v0.jsonl`, Romanian.


Result (`B0_bos_check.csv`): with the fix, **90/90 prompts carry exactly one BOS**
(9 models × 5 prompts × {native template, no template}).


Old path, simulated as `tokenizer.encode(rendered_text, add_special_tokens=True)`:
**2 BOS on 45/45 native-template prompts in all 9 models** (Llama-3.1, Llama-3, Mistral
DPO/SFT, Gemma-2 DPO/SFT, Gemma-1, Llama-2, Mistral-7B-Instruct-v0.3); 1 BOS without a template.
If vLLM's text path adds special tokens (its default for `LLM.generate(str)`), every
saved GMTW generation behind the submitted paper — base and repaired — was produced with
a doubled BOS. To be confirmed on GPU with `--legacy-text-prompts --max 5`, which records
vLLM's own `prompt_token_ids`.


## Confirmed on GPU (vLLM 0.24.0+cu129, A100, GPU 2)


RoLlama3.1-8B-DPO @2257eac4, first 5 standard prompts, greedy, max_tokens 64,
`VLLM_USE_FLASHINFER_SAMPLER=0` (FlashInfer's sampler JIT needs nvcc, absent here;
irrelevant for greedy decoding):


| path | vLLM `prompt_token_ids` BOS count | first ids |
|---|---|---|
| `--legacy-text-prompts` (pre-fix behaviour) | 2,2,2,2,2 | 128000, 128000, 128006 |
| fixed (token ids) | 1,1,1,1,1 | 128000, 128006, 9125 |


**Outputs differ on 5/5 prompts from the first sentence on.** The original campaign pinned
the same vLLM (0.24.0, `repair_study/requirements.txt`) and the same text-prompt path,
so the saved GMTW generations behind the paper (base and repaired) were produced with a
doubled BOS. Files: `vllm_{legacy,fixed}_rollama31.jsonl` (+ `.meta.json`, `.log`).
Hardware note: GPU 1 on this host returns cudaErrorDevicesUnavailable; use GPUs 2–3.



