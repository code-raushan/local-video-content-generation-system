#!/usr/bin/env bash
# One-command setup for a capable Apple Silicon Mac.
# Usage:
#   ./scripts/bootstrap.sh                 # app + UI, no model weights
#   ./scripts/bootstrap.sh --with-models   # app + UI + Kokoro/Whisper/FLUX/LTX (~32 GB)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
WITH_MODELS=0
case "${1:-}" in
  --with-models) WITH_MODELS=1 ;;
  --help|-h)
    echo "Usage: ./scripts/bootstrap.sh [--with-models]"
    echo "  --with-models  also download Kokoro, Whisper, FLUX and LTX (~32 GB)"
    exit 0
    ;;
  "") ;;
  *) echo "unknown option: $1" >&2; exit 2 ;;
esac

if [ "$(uname -s)" != "Darwin" ]; then
  echo "This setup is macOS/Apple Silicon only." >&2
  exit 1
fi
if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew is required: https://brew.sh" >&2
  exit 1
fi

for pkg in ffmpeg node aria2 git; do
  if ! brew list "$pkg" >/dev/null 2>&1; then
    echo "installing $pkg"
    brew install "$pkg"
  fi
done
if ! command -v uv >/dev/null 2>&1; then
  echo "installing uv"
  brew install uv
fi

echo "==> Python environment"
[ -d .venv ] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .
[ -f .env ] || cp .env.example .env

echo "==> Voice + timing environment"
[ -d .venv-audio ] || uv venv --python 3.12 .venv-audio
uv pip install --python .venv-audio/bin/python mlx-audio "misaki[en]" huggingface_hub
uv pip install --python .venv-audio/bin/python \
  "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" || true

echo "==> Image environment"
[ -d .venv-image ] || uv venv --python 3.12 .venv-image
uv pip install --python .venv-image/bin/python mflux

echo "==> Studio UI + renderer"
(cd renderer && npm install)
(cd web && npm install && npm run build)

echo "==> LTX runtime"
if [ ! -d services/ltx-2-mlx ]; then
  git clone --depth 1 https://github.com/dgrauet/ltx-2-mlx.git services/ltx-2-mlx
fi
(cd services/ltx-2-mlx && uv sync --all-extras)

if [ "$WITH_MODELS" = "1" ]; then
  echo "==> Model weights (~32 GB; this is the long step)"
  .venv/bin/python scripts/fetch_model.py mlx-community/Kokoro-82M-8bit models/Kokoro-82M-8bit
  .venv/bin/python scripts/fetch_model.py mlx-community/whisper-large-v3-turbo-asr-fp16 models/whisper-large-v3-turbo
  .venv/bin/python scripts/fetch_model.py mlx-community/flux2-klein-9b-4bit models/flux2-klein-9b-4bit
  .venv/bin/python scripts/fetch_model.py dgrauet/ltx-2.3-mlx-q4 models/ltx-2.3-q4 \
    "transformer-distilled.safetensors" "connector.safetensors" \
    "vae_decoder.safetensors" "vae_encoder.safetensors" "vocoder.safetensors" \
    "audio_vae.safetensors" "spatial_upscaler_x2_v1_1*" "temporal_upscaler_x2_v1_0*" "*.json"
  .venv/bin/python scripts/fetch_model.py mlx-community/gemma-3-12b-it-4bit models/gemma-3-12b-4bit
else
  echo "Skipping model weights. Install from the web Settings → Models, or rerun with --with-models."
fi

source .venv/bin/activate
studio doctor || true
echo
echo "Setup complete."
echo "  source .venv/bin/activate"
echo "  studio serve"
