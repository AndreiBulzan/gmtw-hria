#!/usr/bin/env bash
# Restore the analysis layout from the published data. Run from anywhere inside a clone of the repository:
#     bash paper_artifacts/unpack.sh
# Verifies checksums, copies data/followup/ to results/followup/ (git-ignored) and copies the scripts to
# results/followup/code/, where they expect to run. Refuses to replace an existing file whose content differs
# (some published files are trimmed versions of the originals); set FORCE=1 to replace them anyway.
set -euo pipefail
A="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$A/.." && pwd)"
[ -d "$ROOT/repair_study/rescoring" ] || { echo "repair_study/rescoring not found: run inside a clone of the repository" >&2; exit 1; }
(cd "$A" && sha256sum -c --quiet SHA256SUMS) && echo "checksums OK"
cd "$A/data"
differ=0
while IFS= read -r -d '' f; do
  t="$ROOT/results/$f"
  if [ -e "$t" ] && ! cmp -s "$f" "$t"; then
    [ "$differ" -lt 5 ] && echo "differs: results/$f" >&2
    differ=$((differ + 1))
  fi
done < <(find followup -type f -print0)
if [ "$differ" -gt 0 ] && [ "${FORCE:-0}" != 1 ]; then
  echo "$differ existing files under results/followup/ differ from the published ones; nothing was copied." >&2
  echo "Run in a fresh clone, or set FORCE=1 to replace them." >&2
  exit 1
fi
mkdir -p "$ROOT/results/followup/code"
cp -r followup/. "$ROOT/results/followup/"
cp "$A"/code/analysis/* "$A"/code/generation/* "$ROOT/results/followup/code/"
echo "done: data under results/followup/, scripts under results/followup/code/ (see paper_artifacts/README.md)"



