#!/bin/sh
# Copies the skill and the guide from a checkout of the game repository (docs/agent, written by the server's own test),
# so this repository never carries a hand-made copy. Usage: scripts/sync_docs.sh /path/to/herwin-tcg
set -eu
src="${1:?path to the game repository}/docs/agent"
here="$(cd "$(dirname "$0")/.." && pwd)"
test -f "$src/SKILL.md" && test -f "$src/llms.txt" || { echo "no docs/agent/SKILL.md and llms.txt in $1" >&2; exit 1; }
cp "$src/SKILL.md" "$here/SKILL.md"
cp "$src/llms.txt" "$here/llms.txt"
cp "$src/llms.txt" "$here/docs/API.md"
echo "synced SKILL.md, llms.txt, docs/API.md from $src"
