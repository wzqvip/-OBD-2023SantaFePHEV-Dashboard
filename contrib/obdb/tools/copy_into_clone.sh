#!/usr/bin/env bash
# Copy the drafted files into a clone of OBDb/Hyundai-Santa-Fe-Hybrid, restoring the real file names.
# OBDb file names contain '|' (e.g. 7E4.7EC.220101|fc=1.yaml). Windows/NTFS cannot store '|', so the
# drafts use '+' instead. Run this on Linux, macOS, WSL (inside the Linux filesystem) or a Codespace.
#
# Usage: copy_into_clone.sh <pr1|pr2> <path to clone>
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
case "$1" in
  pr1) src="$here/pr1-confirm-2023" ;;
  pr2) src="$here/pr2-signalset-additions" ;;
  *) echo "first argument must be pr1 or pr2" >&2; exit 1 ;;
esac
dst="$2"
[ -f "$dst/signalsets/v3/default.json" ] || { echo "$dst is not an OBDb vehicle repo clone" >&2; exit 1; }
(cd "$src" && find tests -type f) | while read -r f; do
  target="$dst/$(echo "$f" | tr '+' '|')"
  mkdir -p "$(dirname "$target")"
  cp "$src/$f" "$target"
  echo "copied $target"
done
if [ "$1" = pr2 ]; then
  git -C "$dst" apply "$src/signalset.diff"
  echo "applied signalset.diff"
fi
