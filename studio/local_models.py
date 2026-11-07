"""Adapters for the real local model runtimes.

Each backend lives in its own virtualenv and is invoked as a subprocess, so weights
are released the moment the process exits. Never import mlx/torch in the daemon.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from .config import ROOT
from .util import check, media_duration

AUDIO_PY = ROOT / ".venv-audio/bin/python"
IMAGE_BIN = ROOT / ".venv-image/bin/mflux-generate-flux2"
VIDEO_PY = ROOT / ".venv-video/bin/python"
VIDEO_SCRIPT = ROOT / "services/FastVideo/examples/inference/basic/mlx_wan22_generate.py"
LTX_BIN = ROOT / "services/ltx-2-mlx/.venv/bin/ltx-2-mlx"
LTX_MODEL = ROOT / "models/ltx-2.3-q4"
GEMMA_MODEL = ROOT / "models/gemma-3-12b-4bit"

KOKORO_MODEL = ROOT / "models/Kokoro-82M-8bit"
WHISPER_MODEL = ROOT / "models/whisper-large-v3-turbo"
FLUX_MODEL = ROOT / "models" / "flux2-klein-4b-4bit"
FASTMETAL_MODEL = ROOT / "models/FastMetal-5B-QAD"


def _env() -> dict[str, str]:
    env = {
        "HF_HOME": str(ROOT / "models" / "hf"),
        "PYTHONUNBUFFERED": "1",
    }
    return env


def _run(cmd: list[str], timeout: int, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run with file-backed output.

    Model CLIs emit a lot of progress/log text. Capturing into a pipe can fill the
    64 KB kernel buffer and deadlock the child. A temp file avoids that entirely.
    """
    merged = os.environ.copy()
    merged.update(_env())
    with tempfile.TemporaryFile(mode="w+") as log:
        result = subprocess.run(
            cmd, cwd=str(cwd or ROOT), timeout=timeout,
            stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT, text=True, env=merged,
        )
        log.seek(0)
        output = log.read()
    return subprocess.CompletedProcess(cmd, result.returncode, output, "")


def _fail(name: str, result: subprocess.CompletedProcess) -> None:
    output = (result.stderr or "") + (result.stdout or "")
    raise RuntimeError(f"{name} failed ({result.returncode}): {output[-1200:]}")


# --------------------------------------------------------------------------- voice

def kokoro_tts(text: str, out_wav: Path, cfg: dict[str, Any]) -> float:
    if not AUDIO_PY.exists():
        raise RuntimeError("audio venv missing (.venv-audio)")
    model = str(cfg.get("model") or KOKORO_MODEL)
    voice = str(cfg.get("mlx_voice") or "af_heart")
    speed = float(cfg.get("speed") or 1.0)
    out_wav.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=out_wav.parent) as tmp:
        prefix = "tts"
        result = _run([
            str(AUDIO_PY), "-m", "mlx_audio.tts.generate",
            "--model", model,
            "--text", text,
            "--voice", voice,
            "--speed", str(speed),
            "--output_path", tmp,
            "--file_prefix", prefix,
            "--audio_format", "wav",
        ], timeout=900)
        if result.returncode != 0:
            _fail("kokoro", result)
        files = sorted(Path(tmp).glob("*.wav"))
        if not files:
            _fail("kokoro", result)
        raw = files[0]
        check([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
            "-af", "highpass=f=70,acompressor=threshold=-20dB:ratio=2.0:attack=15:release=200",
            "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(out_wav),
        ], timeout=120)
    return media_duration(out_wav)


# --------------------------------------------------------------------------- align

WHISPER_WORKER = ROOT / "worker" / "align_whisper.py"


def whisper_words(audio: Path, out_json: Path, model: str | None = None) -> list[dict[str, Any]]:
    if not AUDIO_PY.exists() or not WHISPER_WORKER.exists():
        raise RuntimeError("whisper worker missing")
    result = _run([
        str(AUDIO_PY), str(WHISPER_WORKER),
        "--model", str(model or WHISPER_MODEL),
        "--audio", str(audio),
        "--out", str(out_json),
    ], timeout=1800)
    if result.returncode != 0:
        _fail("whisper", result)
    return json.loads(out_json.read_text())


# --------------------------------------------------------------------------- image

def flux_image(prompt: str, out: Path, *, width: int = 704, height: int = 1248,
               seed: int = 7, steps: int = 4, model: str | None = None,
               low_ram: bool = True) -> dict[str, Any]:
    if not IMAGE_BIN.exists():
        raise RuntimeError("image venv missing (.venv-image)")
    out.parent.mkdir(parents=True, exist_ok=True)
    resolved = model or (
        str(FLUX_MODEL) if (FLUX_MODEL / "transformer").exists()
        else "mlx-community/flux2-klein-4b-4bit"
    )
    cmd = [
        str(IMAGE_BIN),
        "--model", resolved,
        "--prompt", prompt,
        "--width", str(width),
        "--height", str(height),
        "--steps", str(steps),
        "--seed", str(seed),
        "--output", str(out),
    ]
    if low_ram:
        cmd.append("--low-ram")
    started = time.time()
    result = _run(cmd, timeout=3600)
    if result.returncode != 0 or not out.exists():
        _fail("mflux", result)
    return {"seconds": round(time.time() - started, 1), "engine": resolved}


# --------------------------------------------------------------------------- video

def fastmetal_video(prompt: str, out: Path, *, width: int = 704, height: int = 1280,
                    frames: int = 81, fps: int = 24, seed: int = 42,
                    fast: bool = False, fast_spatial: bool = True) -> dict[str, Any]:
    if not VIDEO_PY.exists() or not VIDEO_SCRIPT.exists():
        raise RuntimeError("video venv or FastVideo checkout missing")
    model = FASTMETAL_MODEL
    if not (model / "mlx_dit.json").exists():
        raise RuntimeError(f"FastMetal weights missing at {model}")
    out.parent.mkdir(parents=True, exist_ok=True)
    metrics = out.with_suffix(".metrics.json")
    cmd = [
        str(VIDEO_PY), str(VIDEO_SCRIPT),
        "--output-path", str(out),
        "--text-encoder-root", str(model),
        "--mlx-checkpoint", str(model),
        "--vae-root", str(model / "vae"),
        "--prompt", prompt,
        "--width", str(width),
        "--height", str(height),
        "--num-frames", str(frames),
        "--fps", str(fps),
        "--seed", str(seed),
        "--metrics-json", str(metrics),
    ]
    if fast:
        cmd.append("--fast")
    if fast_spatial:
        cmd.extend(["--fast-spatial", "--fast-spatial-sharpen", "1.2"])
    started = time.time()
    result = _run(cmd, timeout=5400)
    if result.returncode != 0 or not out.exists():
        _fail("fastmetal", result)
    meta: dict[str, Any] = {"seconds": round(time.time() - started, 1), "engine": "fastmetal-5b"}
    if metrics.exists():
        try:
            meta.update(json.loads(metrics.read_text()))
        except json.JSONDecodeError:
            pass
    return meta


def ltx_i2v(prompt: str, image: Path, out: Path, *, width: int = 704,
            height: int = 1280, frames: int = 121, fps: int = 24,
            seed: int = 42) -> dict[str, Any]:
    """LTX-2.3 distilled image-to-video, conditioned on an approved still."""
    if not LTX_BIN.exists():
        raise RuntimeError("ltx-2-mlx is not installed (services/ltx-2-mlx/.venv)")
    if not (LTX_MODEL / "transformer-distilled.safetensors").exists():
        raise RuntimeError("LTX-2.3 q4 weights missing")
    if not (GEMMA_MODEL / "model-00001-of-00002.safetensors").exists():
        raise RuntimeError("Gemma 3 12B 4-bit text encoder missing")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(LTX_BIN), "generate",
        "--model", str(LTX_MODEL),
        "--gemma", str(GEMMA_MODEL),
        "--prompt", prompt,
        "--image", str(image), "0", "1.0",
        "--distilled", "--low-ram", "--no-audio",
        "--frames", str(frames), "--frame-rate", str(fps),
        "-H", str(height), "-W", str(width),
        "--seed", str(seed), "-o", str(out),
    ]
    started = time.time()
    result = _run(cmd, timeout=7200)
    if result.returncode != 0 or not out.exists():
        _fail("ltx_i2v", result)
    return {"seconds": round(time.time() - started, 1), "engine": "ltx-2.3-q4-i2v"}


# --------------------------------------------------------------------------- probes

def _fastmetal_ready() -> bool:
    dit = FASTMETAL_MODEL / "mlx_dit.safetensors"
    if not (dit.exists() and dit.stat().st_size > 4_000_000_000):
        return False
    if not (FASTMETAL_MODEL / "mlx_dit.json").exists():
        return False
    encoder = list((FASTMETAL_MODEL / "text_encoder").glob("*.safetensors"))
    vae = list((FASTMETAL_MODEL / "vae").glob("*.safetensors"))
    return bool(encoder and vae)


def status() -> dict[str, Any]:
    return {
        "kokoro": KOKORO_MODEL.exists() and (KOKORO_MODEL / "config.json").exists(),
        "whisper": WHISPER_MODEL.exists(),
        "flux": IMAGE_BIN.exists(),
        "fastmetal": _fastmetal_ready(),
        "ltx": LTX_BIN.exists()
        and (LTX_MODEL / "transformer-distilled.safetensors").exists()
        and (GEMMA_MODEL / "model-00001-of-00002.safetensors").exists(),
        "venv_audio": AUDIO_PY.exists(),
        "venv_image": IMAGE_BIN.exists(),
        "venv_video": VIDEO_PY.exists(),
    }
