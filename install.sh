#!/usr/bin/env bash
# Installs the Remote Job Agent into your projects folder WITHOUT overwriting anything.
# Usage:  bash install.sh [target_dir]     (default: ~/projects/remote-job-agent)
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
TARGET="${1:-$HOME/projects/remote-job-agent}"

echo "Source : $SRC"
echo "Target : $TARGET"
if [ "$SRC" = "$(cd "$TARGET" 2>/dev/null && pwd || echo none)" ]; then
  echo "Already running inside the target folder - nothing to copy."
else
  mkdir -p "$TARGET"
  if [ -n "$(ls -A "$TARGET" 2>/dev/null)" ]; then
    echo "Target is not empty. Existing files are kept; only missing files are added."
  fi
  copied=0; skipped=0
  while IFS= read -r -d '' f; do
    rel="${f#$SRC/}"
    case "$rel" in install.sh|INSTALL.md|*.pyc|*/__pycache__/*|data/jobs.db) continue;; esac
    if [ -e "$TARGET/$rel" ]; then
      echo "  kept existing: $rel"; skipped=$((skipped+1))
    else
      mkdir -p "$(dirname "$TARGET/$rel")"; cp -p "$f" "$TARGET/$rel"; copied=$((copied+1))
    fi
  done < <(find "$SRC" -type f -print0)
  cp -n "$SRC/install.sh" "$SRC/INSTALL.md" "$TARGET/" 2>/dev/null || true
  echo "Copied $copied files, kept $skipped existing."
fi

cd "$TARGET"
command -v python3 >/dev/null || { echo "python3 not found: run 'xcode-select --install' and retry."; exit 1; }
python3 - <<'PY'
import sys
assert sys.version_info >= (3, 9), "Python 3.9+ needed, found %s" % sys.version
print("python3 %d.%d OK" % sys.version_info[:2])
PY
python3 -m unittest discover -s tests 2>&1 | tail -1
python3 scripts/jobs.py stats >/dev/null && echo "Database ready: data/jobs.db"
echo
echo "Next:"
echo "  1. Put config/me.md and config/master_resume.md (private, not in git) in config/"
echo "  2. python3 scripts/jobs.py companies --check     # validate company career boards"
echo "  3. cd \"$TARGET\" && claude     then type:  Find today's remote jobs"
