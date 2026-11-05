"""Procedural editorial stills.

Deliberately abstract/architectural rather than fake-photographic: it looks intentional,
stays on-brand across scenes, and never lands in the uncanny valley. The real image
backend (mflux / FLUX.2 klein) plugs into the same interface.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

COOL = (60, 96, 140)


def _hex(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _seed(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:12], 16)


def _vertical_gradient(w: int, h: int, top: tuple[int, int, int],
                       bottom: tuple[int, int, int]) -> np.ndarray:
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top_arr = np.array(top, dtype=np.float32)[None, None, :]
    bottom_arr = np.array(bottom, dtype=np.float32)[None, None, :]
    row = top_arr * (1 - t) + bottom_arr * t
    return np.repeat(row, w, axis=1)


def _add_radial(canvas: np.ndarray, cx: float, cy: float, radius: float,
                color: tuple[int, int, int], strength: float, power: float = 2.4) -> np.ndarray:
    h, w = canvas.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    dist = np.sqrt((x - cx * w) ** 2 + (y - cy * h) ** 2) / (radius * max(w, h))
    glow = np.clip(1.0 - dist, 0.0, 1.0) ** power
    return canvas + (glow * strength)[..., None] * np.array(color, dtype=np.float32)


def _add_beam(canvas: np.ndarray, angle: float, width_frac: float, offset: float,
              color: tuple[int, int, int], strength: float) -> np.ndarray:
    h, w = canvas.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = x / w - 0.5
    ny = y / h - 0.5
    proj = nx * math.cos(angle) + ny * math.sin(angle)
    band = np.exp(-((proj - offset) ** 2) / (2 * (width_frac ** 2)))
    return canvas + (band * strength)[..., None] * np.array(color, dtype=np.float32)


def _grain(canvas: np.ndarray, rng: np.random.Generator, amount: float) -> np.ndarray:
    noise = rng.normal(0, amount, canvas.shape[:2])[..., None]
    return canvas + noise


def _vignette(canvas: np.ndarray, strength: float = 0.62) -> np.ndarray:
    h, w = canvas.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (x - w / 2) / (w / 2)
    ny = (y - h / 2) / (h / 2)
    r = np.sqrt(nx ** 2 + ny ** 2) / math.sqrt(2)
    mask = np.clip(1.0 - strength * (r ** 1.9), 0.0, 1.0)[..., None]
    return canvas * mask


def _masks(w: int, h: int, rng: np.random.Generator,
           variant: int) -> tuple[Image.Image, Image.Image]:
    """Two additive light masks: primary accent, secondary accent."""
    m1 = Image.new("L", (w, h), 0)
    m2 = Image.new("L", (w, h), 0)
    d1, d2 = ImageDraw.Draw(m1), ImageDraw.Draw(m2)

    if variant == 0:  # concentric arcs, off-centre
        cx = int(w * rng.uniform(0.3, 0.72))
        cy = int(h * rng.uniform(0.3, 0.62))
        start = float(rng.uniform(0, 360))
        for i in range(7):
            r = int(w * (0.13 + i * 0.072))
            box = (cx - r, cy - r, cx + r, cy + r)
            d1.arc(box, start=start + i * 8, end=start + 210 + i * 6,
                   fill=int(150 - i * 16), width=max(1, 3 - i // 3))
        dot = int(w * 0.012)
        d2.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=230)
        for k in range(9):
            angle = start + k * 40
            x2 = cx + int(math.cos(math.radians(angle)) * w * 0.34)
            y2 = cy + int(math.sin(math.radians(angle)) * w * 0.34)
            d2.line((cx, cy, x2, y2), fill=26, width=1)

    elif variant == 1:  # architectural light columns
        count = 5 + int(rng.integers(0, 4))
        margin = w * 0.14
        span = w - margin * 2
        for i in range(count):
            cx = margin + span * i / max(1, count - 1) + rng.uniform(-10, 10)
            width = rng.uniform(3, 22)
            top = h * rng.uniform(0.1, 0.34)
            bottom = h * rng.uniform(0.66, 0.94)
            alpha = int(rng.uniform(18, 52))
            d1.rectangle((cx - width / 2, top, cx + width / 2, bottom), fill=alpha)
            d2.line((cx - width / 2 - 8, bottom, cx + width / 2 + 8, bottom),
                    fill=int(rng.uniform(120, 220)), width=2)
        d2.line((w * 0.08, h * 0.82, w * 0.92, h * 0.82), fill=30, width=1)

    elif variant == 2:  # horizon, sun arc, perspective grid
        horizon = int(h * rng.uniform(0.56, 0.68))
        d1.line((0, horizon, w, horizon), fill=170, width=2)
        cx = int(w * rng.uniform(0.32, 0.68))
        r = int(w * rng.uniform(0.17, 0.26))
        d2.arc((cx - r, horizon - r, cx + r, horizon + r), start=180, end=360,
               fill=210, width=2)
        d2.ellipse((cx - 5, horizon - 5, cx + 5, horizon + 5), fill=240)
        for i in range(1, 8):
            y = horizon + int(h * 0.012 * i * i)
            d1.line((0, y, w, y), fill=max(8, 40 - i * 4), width=1)
        for i in range(-4, 5):
            d1.line((w / 2 + i * w * 0.06, horizon, w / 2 + i * w * 0.22, h),
                    fill=14, width=1)

    else:  # diagonal shards with lit edges
        for i in range(4):
            x0 = w * rng.uniform(-0.15, 0.75)
            skew = w * rng.uniform(0.16, 0.42)
            top = h * rng.uniform(-0.08, 0.22)
            height = h * rng.uniform(0.55, 1.0)
            pts = [(x0, top), (x0 + skew, top),
                   (x0 + skew * 0.42, top + height), (x0 - skew * 0.58, top + height)]
            if i % 2 == 0:
                d1.polygon(pts, fill=int(rng.uniform(6, 16)))
            d2.line([pts[0], pts[1]], fill=int(rng.uniform(140, 235)), width=2)
            d2.line([pts[1], pts[2]], fill=int(rng.uniform(40, 90)), width=1)

    # fine scanlines for texture
    for y in range(0, h, 6):
        d2.line((0, y, w, y), fill=3, width=1)

    m1 = m1.filter(ImageFilter.GaussianBlur(radius=1.1))
    m2 = m2.filter(ImageFilter.GaussianBlur(radius=0.5))
    return m1, m2


def render_still(path: Path, *, prompt: str, palette: dict[str, str], seed: int,
                 width: int = 1080, height: int = 1920) -> Path:
    rng = np.random.default_rng(seed ^ _seed(prompt[:60]))
    variant = seed % 4

    bg = _hex(palette.get("bg", "#07080A"))
    panel = _hex(palette.get("panel", "#14171C"))
    accent = _hex(palette.get("accent", "#FF4D2E"))
    accent2 = _hex(palette.get("accent2", "#F2C14E"))

    canvas = _vertical_gradient(
        width, height, tuple(int(c * 1.15) for c in bg),
        tuple(int(bg[i] * 0.5 + panel[i] * 0.8) for i in range(3)),
    )
    canvas = _add_radial(canvas, rng.uniform(0.25, 0.75), rng.uniform(0.18, 0.42),
                         rng.uniform(0.28, 0.45), accent, rng.uniform(0.18, 0.32), power=3.4)
    canvas = _add_radial(canvas, rng.uniform(0.2, 0.85), rng.uniform(0.6, 0.9),
                         rng.uniform(0.4, 0.7), accent2, rng.uniform(0.04, 0.10))
    canvas = _add_radial(canvas, rng.uniform(0.1, 0.3), rng.uniform(0.1, 0.35),
                         0.55, COOL, rng.uniform(0.12, 0.22), power=2.0)
    canvas = _add_beam(canvas, rng.uniform(-0.9, 0.9), rng.uniform(0.04, 0.1),
                       rng.uniform(-0.35, 0.35), accent, rng.uniform(0.05, 0.10))

    m1, m2 = _masks(width, height, rng, variant)
    a1 = np.asarray(m1, dtype=np.float32)[..., None] / 255.0
    a2 = np.asarray(m2, dtype=np.float32)[..., None] / 255.0
    canvas = canvas + a1 * np.array(accent, dtype=np.float32) * 0.70
    canvas = canvas + a2 * np.array(accent2, dtype=np.float32) * 0.80

    arr = _grain(canvas, rng, rng.uniform(3.0, 5.5))
    arr = _vignette(arr, 0.66)
    arr = np.power(np.clip(arr / 255.0, 0, 1), 1.18) * 1.16 * 255.0
    arr = np.clip(arr, 0, 255).astype(np.uint8)

    out = Image.fromarray(arr).filter(ImageFilter.GaussianBlur(radius=0.25))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path, "JPEG", quality=93, subsampling=0, optimize=True)
    return path


def render_thumb(path: Path, source: Path, width: int = 270, height: int = 480) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as img:
        img = img.convert("RGB").resize((width, height), Image.LANCZOS)
        img.save(path, "JPEG", quality=85)
    return path


PROMPT_TEMPLATES = {
    "default": "abstract architectural composition, deep shadow, practical light, "
               "editorial photography, 35mm, film grain",
    "end_card": "minimal dark gradient field, single warm highlight, generous negative space",
}


def prompt_for(scene: dict, style: str) -> str:
    base = scene.get("visual") or PROMPT_TEMPLATES["default"]
    return f"{base}. {style}. No text, no logos, no watermarks."
