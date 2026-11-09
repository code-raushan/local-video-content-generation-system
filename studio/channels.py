"""Create and update channel configuration bundles."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

import yaml

from .config import CHANNELS, load_channel


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not slug:
        raise ValueError("channel name must contain letters or numbers")
    return slug


def create_channel(
    name: str,
    *,
    slug: str | None = None,
    source: str = "tech-ai",
    niche: str = "",
    positioning: str = "",
    audience: str = "",
    tone: str | list[str] = "",
    point_of_view: str = "",
    accent: str = "",
    handle: str = "",
    mode: str = "shorts",
) -> dict[str, Any]:
    """Copy a channel bundle, then replace the parts that make it a new brand.

    A channel is a configuration bundle, not a social login. It owns the niche,
    audience, positioning, tone, palette, visual world, voice, template pool,
    cadence and autonomy policy. The number of channels is limited only by the
    `channels/` directory; there is no two-channel cap.
    """
    slug = _slug(slug or name)
    target = CHANNELS / slug
    if target.exists():
        raise FileExistsError(f"channel already exists: {slug}")
    origin = CHANNELS / source
    if not origin.exists():
        raise FileNotFoundError(f"source channel not found: {source}")

    shutil.copytree(origin, target)
    channel_path = target / "channel.yaml"
    channel = yaml.safe_load(channel_path.read_text()) or {}
    channel["slug"] = slug
    channel["name"] = name.strip() or slug.replace("-", " ").title()
    if niche:
        channel["niche"] = niche.strip()
    if positioning:
        channel["positioning"] = positioning.strip()
    if audience:
        channel["audience"] = audience.strip()
    if tone:
        channel["tone"] = [t.strip() for t in (tone if isinstance(tone, list) else tone.split(",")) if t.strip()]
    if point_of_view:
        channel["point_of_view"] = point_of_view.strip()
    longform = str(mode).lower() == "longform"
    content = channel.setdefault("content", {})
    content["mode"] = "longform" if longform else "shorts"
    content["orientation"] = "landscape" if longform else "vertical"
    content["caption_mode"] = "documentary" if longform else "clean"
    content.setdefault("series_name", channel["name"])
    content.setdefault("duration_policy", "standard")
    defaults = channel.setdefault("defaults", {})
    if longform:
        content["target_minutes"] = 18.0
        defaults["target_seconds"] = 1080
        defaults["template_pool"] = ["documentary"]
        defaults["hero_shots"] = 0
    else:
        if defaults.get("template_pool") == ["documentary"]:
            defaults["template_pool"] = ["contrarian", "what_if", "myth_reality", "three_mistakes", "mechanism"]
        defaults["target_seconds"] = 24
        defaults.setdefault("hero_shots", 1)
    channel_path.write_text(yaml.safe_dump(channel, sort_keys=False))

    brand_path = target / "brand.yaml"
    if brand_path.exists():
        brand = yaml.safe_load(brand_path.read_text()) or {}
        if accent:
            brand.setdefault("palette", {})["accent"] = accent.strip()
        brand["handle"] = (handle.strip() or f"@{slug}")
        brand_path.write_text(yaml.safe_dump(brand, sort_keys=False))

    load_channel.cache_clear()
    from . import db
    db.sync_channels()
    return load_channel(slug)
