#!/usr/bin/env bash
# Restore the analysis layout from the archived data. Run from anywhere inside a clone of the repository:
#     bash paper_artifacts/unpack.sh
# Verifies checksums, extracts data/*.tar.gz into results/followup/... (git-ignored) and copies the scripts to
# results/followup/code/, where they expect to run.
set -euo pipefail
A="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$A/.." && pwd)"
[ -d "$ROOT/repair_study/rescoring" ] || { echo "repair_study/rescoring not found: run inside a clone of the repository" >&2; exit 1; }
(cd "$A" && sha256sum -c --quiet SHA256SUMS) && echo "checksums OK"
cd "$ROOT"
for t in "$A"/data/*.tar.gz; do echo "extracting $(basename "$t")"; tar xzf "$t"; done
mkdir -p results/followup/code
cp "$A"/code/analysis/* "$A"/code/generation/* results/followup/code/
echo "done: data under results/followup/, scripts under results/followup/code/ (see paper_artifacts/README.md)"



