#!/usr/bin/env bash
# EKOS RFC 0319 §6: the EKOS image must not change a single file of Superset's own. Compares every file of
# Superset's code (the `superset` package and the frontend assets) in the built image with the upstream image
# it is built from. Added packages (ekos_superset, the drivers) are allowed; a changed or removed Superset file
# fails.
set -euo pipefail
image="${1:?usage: check-no-patches.sh <ekos image> <upstream image>}"
upstream="${2:?usage: check-no-patches.sh <ekos image> <upstream image>}"
list() {
  docker run --rm --entrypoint sh "$1" -c '
    root=$(/app/.venv/bin/python -c "import os, superset; print(os.path.dirname(superset.__file__))")
    cd "$root" && find . -type f ! -name "*.pyc" -print0 | sort -z | xargs -0 sha256sum'
}
ours=$(mktemp)
theirs=$(mktemp)
trap 'rm -f "$ours" "$theirs"' EXIT
list "$image" > "$ours"
list "$upstream" > "$theirs"
if ! diff -q "$theirs" "$ours" > /dev/null; then
  echo "Superset's own files differ from $upstream:" >&2
  diff "$theirs" "$ours" | head -40 >&2
  exit 1
fi
echo "no patches: $(wc -l < "$ours") Superset files identical to $upstream"
