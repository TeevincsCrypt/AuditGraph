#!/usr/bin/env bash
# Fetch the FinanceBench open-source split (150 questions, gold answers, evidence) and the 84 source PDFs it uses,
# pinned to an exact upstream commit so every run reads identical documents. License: CC BY-NC 4.0 (patronus-ai).
set -euo pipefail
COMMIT=cc39aeb4afdf33909ee1412188bf89035950c2eb
DEST="$(cd "$(dirname "$0")/.." && pwd)/data/fb_repo"
if [ ! -d "$DEST/.git" ]; then
  git clone --filter=blob:none --no-checkout --sparse https://github.com/patronus-ai/financebench "$DEST"
fi
cd "$DEST"
git fetch --quiet origin "$COMMIT" || true
git sparse-checkout set --no-cone /README.md /data/
git checkout --quiet "$COMMIT"
docs=$(python3 -c "import json;print('\n'.join(sorted({json.loads(l)['doc_name'] for l in open('data/financebench_open_source.jsonl')})))")
git sparse-checkout set --no-cone /README.md /data/ $(for d in $docs; do echo "/pdfs/$d.pdf"; done)
echo "FinanceBench @ $COMMIT: $(wc -l < data/financebench_open_source.jsonl) questions, $(ls pdfs | wc -l) PDFs in $DEST"
