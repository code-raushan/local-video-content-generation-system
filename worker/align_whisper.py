"""Whisper word alignment worker (runs inside .venv-audio)."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    os.environ.setdefault("HF_HOME", str(Path(__file__).resolve().parent.parent / "models" / "hf"))

    from mlx_audio.stt.generate import generate_transcription

    tmp = Path(args.out).with_suffix("")
    segments = generate_transcription(
        model=args.model,
        audio=args.audio,
        output_path=str(tmp),
        format="json",
        verbose=False,
        word_timestamps=True,
        language="en",
    )

    words = []
    for segment in getattr(segments, "segments", []) or []:
        for word in segment.get("words", []) or []:
            text = str(word.get("word", "")).strip()
            if not text:
                continue
            words.append({
                "word": text,
                "start": round(float(word.get("start", 0.0)), 3),
                "end": round(float(word.get("end", 0.0)), 3),
            })
    Path(args.out).write_text(json.dumps(words, indent=2))
    print(json.dumps({"words": len(words), "text": getattr(segments, "text", "")[:120]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
