#!/usr/bin/env bash
# HTML -> PDF on macOS without extra installs.
# Usage: bash scripts/to_pdf.sh applications/<id>-<slug>/resume.html Hafiz_Abdullah_Resume.pdf
# Output goes next to the input file. Tries Google Chrome / Edge / Brave headless, then macOS cupsfilter.
set -euo pipefail
IN="$1"; NAME="${2:-$(basename "${IN%.*}").pdf}"
DIR="$(cd "$(dirname "$IN")" && pwd)"; OUT="$DIR/$NAME"; ABS="$DIR/$(basename "$IN")"
for B in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
         "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" \
         "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
         "$(command -v chromium 2>/dev/null || true)" "$(command -v google-chrome 2>/dev/null || true)"; do
  if [ -n "$B" ] && [ -x "$B" ]; then
    "$B" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="$OUT" "file://$ABS" >/dev/null 2>&1 && { echo "PDF: $OUT"; exit 0; }
  fi
done
if command -v cupsfilter >/dev/null; then
  cupsfilter "$ABS" > "$OUT" 2>/dev/null && { echo "PDF (cupsfilter): $OUT"; exit 0; }
fi
echo "No PDF converter found. Open $ABS in a browser and use Print > Save as PDF as $NAME." >&2
exit 1
