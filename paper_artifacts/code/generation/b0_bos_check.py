"""B0 -- verify exactly one BOS per prompt after the run_vllm_batch.py fix.


For each model (pinned commit), 5 GMTW-Ro prompts, template modes native / none:
  new_path_bos   BOS count in the token ids the fixed script sends to vLLM
  old_path_bos   BOS count the pre-fix path produced: rendered text re-encoded with
                 add_special_tokens=True (what llm.generate(str) does via the tokenizer)
Writes B0_bos_check.csv and B0_tokenizer_hashes.csv; exits non-zero if any new-path
prompt does not carry exactly one BOS.
"""
from __future__ import annotations


import csv
import hashlib
import json
import pathlib
import re
import sys


REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
OUT = REPO / "results/followup/B0_bos"
from transformers import AutoTokenizer  # noqa: E402
import run_vllm_batch as rvb  # noqa: E402


MODELS = {
    "Llama-3.1": ("OpenLLM-Ro/RoLlama3.1-8b-Instruct-DPO-2025-04-23", "2257eac4e508"),
    "Llama-3": ("OpenLLM-Ro/RoLlama3-8b-Instruct-DPO-2025-04-23", "466399be2655"),
    "Mistral (DPO)": ("OpenLLM-Ro/RoMistral-7b-Instruct-DPO-2025-04-23", "a4149942a6c4"),
    "Mistral (SFT)": ("OpenLLM-Ro/RoMistral-7b-Instruct-2025-04-23", "2792fc0278e4"),
    "Gemma-2 (DPO)": ("OpenLLM-Ro/RoGemma2-9b-Instruct-DPO-2025-04-23", "c6045617d4b8"),
    "Gemma-2 (SFT)": ("OpenLLM-Ro/RoGemma2-9b-Instruct-2025-04-23", "7236b9299798"),
    "Gemma-1": ("OpenLLM-Ro/RoGemma-7b-Instruct-DPO", "de304fdd261f"),
    "Llama-2": ("OpenLLM-Ro/RoLlama2-7b-Instruct", "a65d9b4afac4"),
    "Mistral parent": ("mistralai/Mistral-7B-Instruct-v0.3", "c170c708c41d"),
}




def hf_token():
    for line in (REPO / "tokens.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(?:export\s+)?HUGGINGFACE_HUB_TOKEN=(.*)$", line)
        if m:
            return m.group(1).strip().strip("'\"")




def main():
    OUT.mkdir(parents=True, exist_ok=False)
    tok_secret = hf_token()
    prompts = []
    for line in open(REPO / "data/gmtw_ro_v0.jsonl", encoding="utf-8"):
        r = json.loads(line)
        prompts.append((r["instance_id"], r["prompt_ro"]))
        if len(prompts) == 5:
            break
    rows, hashes, bad = [], [], 0
    from huggingface_hub import HfApi
    api = HfApi(token=tok_secret)
    for fam, (repo, short) in MODELS.items():
        sha = api.model_info(repo, revision=short).sha
        tok = AutoTokenizer.from_pretrained(repo, revision=sha, token=tok_secret)
        hashes.append({"family": fam, "repo_id": repo, "commit": sha,
                       "bos_token": tok.bos_token, "bos_id": tok.bos_token_id,
                       "tokenizer_sha256": rvb.tokenizer_fingerprint(tok),
                       "chat_template_sha256": rvb.sha256_text(tok.chat_template),
                       "adds_bos_by_default":
                           tok.encode("x", add_special_tokens=True)[:1] == [tok.bos_token_id]})
        for mode in ("native", "none"):
            for iid, p in prompts:
                rendered, ids = rvb.encode_prompt(tok, p, mode)
                old_ids = tok.encode(rendered, add_special_tokens=True)
                nb, ob = rvb.bos_count(tok, ids), rvb.bos_count(tok, old_ids)
                bad += int(nb != 1)
                rows.append({"family": fam, "repo_id": repo, "commit": sha[:12],
                             "template_mode": mode, "instance_id": iid,
                             "new_path_bos": nb, "old_path_bos": ob,
                             "first_tokens_new": " ".join(tok.convert_ids_to_tokens(ids[:4])),
                             "n_tokens": len(ids)})
        print(f"{fam:16} bos={tok.bos_token!r:22} new={[r['new_path_bos'] for r in rows[-10:]]} "
              f"old={[r['old_path_bos'] for r in rows[-10:]]}", flush=True)
    for name, data in (("B0_bos_check.csv", rows), ("B0_tokenizer_hashes.csv", hashes)):
        with open(OUT / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    print("prompts with BOS count != 1 on the new path:", bad)
    sys.exit(1 if bad else 0)




if __name__ == "__main__":
    main()



