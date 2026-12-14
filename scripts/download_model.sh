#!/bin/bash
# Download tagger v4 into models/tagger-v4 and check it.
#   scripts/download_model.sh          8-bit model for the CPU (about 100 MB)
#   scripts/download_model.sh --full   also the full weights for the Apple GPU (about 560 MB more)
set -euo pipefail
cd "$(dirname "$0")/.."
BASE=https://github.com/nathanvonhatten/EDSL-model/releases/download/v4
fetch() {  # name sha256
  curl -fL --progress-bar -o "models/$1" "$BASE/$1"
  echo "$2  models/$1" | shasum -a 256 -c -
  tar xzf "models/$1" -C models
  rm "models/$1"
}
mkdir -p models
fetch tagger-v4-cpu.tar.gz ea15339e556d3febaf81af79454cc8d459a15ccf2afb3a87032eab812b551abf
if [[ "${1:-}" == "--full" ]]; then
  fetch tagger-v4-weights.tar.gz 62bd3330a957e43a47657d9f48c7963bae7ed568ff31f4a7c3738201c2318ca9
fi
echo "model ready in models/tagger-v4"
