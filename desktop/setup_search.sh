#!/usr/bin/env bash
# Run from the Sesameball project root on Ubuntu 26.04 amd64.
set -euo pipefail
base="$HOME/.local/share/sesameball-desktop"
mkdir -p "$base"/{pgpkg,models}
uv pip install --python .venv/bin/python --target "$base/deps" 'psycopg[binary]' onnxruntime tokenizers==0.21.4 numpy
if ! test -f "$base/pgpkg/usr/lib/postgresql/18/lib/vector.so"; then
  (
    cd "$(mktemp -d)"
    apt-get download postgresql-18 postgresql-client-18 postgresql-18-pgvector libpq5 libnuma1 libicu78 liburing2
    for pkg in *.deb; do dpkg-deb -x "$pkg" "$base/pgpkg"; done
  )
fi
fetch() (
  mkdir -p "$base/models/$1"
  cd "$base/models/$1"
  url="https://huggingface.co/Xenova/$2/resolve/main"
  if ! test -s tokenizer.json; then
    curl --http1.1 -fsSL --retry 3 "$url/tokenizer.json" -o tokenizer.tmp
    mv tokenizer.tmp tokenizer.json
  fi
  file=model_quantized.onnx
  if ! echo "$3  $file" | sha256sum --status -c -; then
    curl --http1.1 -fsSL -C - --retry 4 --retry-all-errors "$url/onnx/$file" -o "$file.part"
    echo "$3  $file.part" | sha256sum -c -
    mv "$file.part" "$file"
  fi
)
fetch embed bge-small-zh-v1.5 15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc
fetch rank bge-reranker-base dd98f3e67837d23210a6b7550c08cced4f61845b940ac45be3565840a10f3244
