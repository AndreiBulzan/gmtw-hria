"""REV -- model inventory for Supplementary Table S1: Hugging Face commit (from the pinned local snapshot),
SHA-256 of the tokenizer file and of the chat-template string, for every model in the controlled rerun."""
from __future__ import annotations


import glob
import hashlib
import json
import pathlib
import sys


HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import interim_analysis as ia  # noqa: E402


M = pathlib.Path("/mnt/DE01/Groundtruth/bmorariu/models")
REPOS = ["meta-llama__Llama-3.1-8B-Instruct", "meta-llama__Meta-Llama-3-8B-Instruct", "google__gemma-2-9b-it",
         "google__gemma-7b-it", "OpenLLM-Ro__RoLlama3.1-8b-Instruct-DPO-2025-04-23",
         "OpenLLM-Ro__RoLlama3-8b-Instruct-DPO-2025-04-23", "OpenLLM-Ro__RoGemma2-9b-Instruct-DPO-2025-04-23",
         "OpenLLM-Ro__RoGemma2-9b-Instruct-2025-04-23", "OpenLLM-Ro__RoMistral-7b-Instruct-DPO-2025-04-23",
         "OpenLLM-Ro__RoMistral-7b-Instruct-2025-04-23", "OpenLLM-Ro__RoLlama2-7b-Instruct@", "OpenLLM-Ro__RoGemma-7b-Instruct-DPO@"]
rows = []
for r in REPOS:
    d = pathlib.Path(sorted(glob.glob(str(M / (r if r.endswith("@") else r + "@") ) + "*"))[0])
    repo, commit = d.name.split("@")
    tok = d / "tokenizer.json" if (d / "tokenizer.json").exists() else d / "tokenizer.model"
    tc = json.loads((d / "tokenizer_config.json").read_text())
    tmpl = tc.get("chat_template")
    if tmpl is None and (d / "chat_template.jinja").exists():
        tmpl = (d / "chat_template.jinja").read_text()
    if isinstance(tmpl, list):
        tmpl = json.dumps(tmpl, sort_keys=True)
    rows.append({"repo_id": repo.replace("__", "/"), "commit": commit, "tokenizer_file": tok.name,
                 "tokenizer_sha256": hashlib.sha256(tok.read_bytes()).hexdigest(),
                 "chat_template_sha256": hashlib.sha256((tmpl or "").encode()).hexdigest() if tmpl else "none"})
ia.write(HERE.parent / "REV/model_inventory.csv", rows)
for x in rows:
    print(x["repo_id"], x["commit"][:12], x["tokenizer_sha256"][:12], x["chat_template_sha256"][:12])



