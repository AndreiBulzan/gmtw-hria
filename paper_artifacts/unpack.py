#!/usr/bin/env python3
"""Restore the analysis layout from paper_artifacts/data/ (standard library only; Python 3.8+).


Run from anywhere inside a clone of the repository:
    python3 paper_artifacts/unpack.py          (or: bash paper_artifacts/unpack.sh)


1. Checks SHA256SUMS for every file in paper_artifacts/.
2. Expands every data/followup/**/*.bundle.jsonl (one line per original file: path, sha256, content) and copies
   the remaining data files, all into results/followup/ (git-ignored), checking each restored file's sha256.
3. Copies the scripts in code/ to results/followup/code/, where they expect to run.
Refuses to replace an existing file whose content differs (some published files are trimmed versions of the
originals); set FORCE=1 to replace them anyway.
"""
import hashlib
import json
import os
import pathlib
import shutil
import sys


A = pathlib.Path(__file__).resolve().parent
ROOT = A.parent
DATA = A / "data" / "followup"
DEST = ROOT / "results" / "followup"




def sha(b):
    return hashlib.sha256(b).hexdigest()




def main():
    if not (ROOT / "repair_study" / "rescoring").is_dir():
        sys.exit("repair_study/rescoring not found: run inside a clone of the repository")
    bad = []
    for line in (A / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        h, name = line.split("  ", 1)
        p = A / name
        if not p.is_file() or sha(p.read_bytes()) != h:
            bad.append(name)
    if bad:
        sys.exit(f"{len(bad)} files fail SHA256SUMS, e.g. {bad[:3]}")
    print("checksums OK")


    files = {}
    for p in sorted(DATA.rglob("*")):
        if not p.is_file():
            continue
        if p.name.endswith(".bundle.jsonl"):
            with open(p, encoding="utf-8", newline="") as fh:
                for line in fh:
                    r = json.loads(line)
                    b = r["content"].encode("utf-8")
                    if sha(b) != r["sha256"]:
                        sys.exit(f"corrupted entry {r['path']} in {p.name}")
                    files[r["path"]] = b
        else:
            files[str(p.relative_to(DATA))] = p.read_bytes()


    differ = [k for k, b in files.items() if (DEST / k).is_file() and (DEST / k).read_bytes() != b]
    if differ and os.environ.get("FORCE") != "1":
        for k in differ[:5]:
            print(f"differs: results/followup/{k}", file=sys.stderr)
        sys.exit(f"{len(differ)} existing files under results/followup/ differ from the published ones; nothing was "
                 "copied. Run in a fresh clone, or set FORCE=1 to replace them.")
    for k, b in files.items():
        t = DEST / k
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(b)
    (DEST / "code").mkdir(parents=True, exist_ok=True)
    n = 0
    for sub in ("analysis", "generation"):
        for p in sorted((A / "code" / sub).iterdir()):
            shutil.copy2(p, DEST / "code" / p.name)
            n += 1
    print(f"done: {len(files)} data files under results/followup/, {n} scripts under results/followup/code/ "
          "(see paper_artifacts/README.md)")




if __name__ == "__main__":
    main()



