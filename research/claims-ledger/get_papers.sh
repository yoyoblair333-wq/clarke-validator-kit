#!/bin/sh
# Regenerate the pinned text layer of the five papers into ./papers.
# Needs git and pdftotext (poppler). The .txt files are byte-identical to the
# ones the ledger was built from when made with poppler 24.02.0; verify.py
# checks their SHA-256 either way.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
COMMIT=9ffae92cf4d102a8527a074eafbbd830af2ea721
TMP=$(mktemp -d)
git clone -q https://github.com/genlayerlabs/research.git "$TMP/research"
git -C "$TMP/research" checkout -q "$COMMIT"
mkdir -p "$HERE/papers"
for f in "$TMP"/research/papers/*.pdf; do
  b=$(basename "$f" .pdf)
  cp "$f" "$HERE/papers/$b.pdf"
  pdftotext -layout "$f" "$HERE/papers/$b.txt"
done
rm -rf "$TMP"
( cd "$HERE/papers" && sha256sum ./*.pdf ./*.txt )
