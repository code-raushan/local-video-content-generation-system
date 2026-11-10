"""Project paths, settings and per-channel configuration."""
from __future__ import annotations

import copy
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
VAR = ROOT / "var"
PROJECTS = ROOT / "projects"
CHANNELS = ROOT / "channels"
TEMPLATES = ROOT / "templates"
MODELS = ROOT / "models"
WEB_DIST = ROOT / "web" / "dist"
RENDERER = ROOT / "renderer"


def _load_env() -> None:
    """Load .env without adding a dependency. Existing env always wins."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


_load_env()

DEFAULT_SETTINGS: dict[str, Any] = {
    "backends": {
        "llm": "auto",          # auto | none
        "llm_model": "",
        "research": "auto",     # auto | none
        "stills": "procedural",  # procedural | mflux
        "stills_model": "",     # optional relative model path; auto prefers 9B
        "motion": "none",       # none | ltx
        "voice": "say",         # say | mlx
        "music": "synth",       # synth | acestep
        "align": "heuristic",   # heuristic | whisper
    },
    "images": {
        "steps": 8,
        "guidance": 3.5,
    },
    "render": {
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "crf": 18,
    },
    "limits": {
        "max_scene_seconds": 8.0,
        "min_scene_seconds": 2.5,
        "max_total_seconds": 60,
        "render_concurrency": 2,
    },
    "automation": {
        "nightly_enabled": False,
        "nightly_hour": 1,
        "telegram_enabled": False,
    },
    "safety": {
        "min_free_gb": 8,
        "min_available_ram_gb": 12,
        "pause_on_battery": True,
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def ensure_dirs() -> None:
    for path in (VAR, PROJECTS, MODELS, VAR / "logs", VAR / "bench"):
        path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def settings() -> dict[str, Any]:
    ensure_dirs()
    data: dict[str, Any] = {}
    path = VAR / "settings.yaml"
    if path.exists():
        data = yaml.safe_load(path.read_text()) or {}
    merged = _deep_merge(DEFAULT_SETTINGS, data)

    # Lightweight env overrides, useful for the daemon/CI.
    env_map = {
        "STUDIO_STILLS": ("backends", "stills"),
        "STUDIO_MOTION": ("backends", "motion"),
        "STUDIO_VOICE": ("backends", "voice"),
        "STUDIO_MUSIC": ("backends", "music"),
    }
    for env, (section, key) in env_map.items():
        if os.getenv(env):
            merged[section][key] = os.environ[env]
    return merged


def refresh_settings() -> dict[str, Any]:
    settings.cache_clear()
    return settings()


def save_settings(data: dict[str, Any]) -> None:
    ensure_dirs()
    merged = _deep_merge(settings(), data)
    (VAR / "settings.yaml").write_text(yaml.safe_dump(merged, sort_keys=False))
    refresh_settings()


# --------------------------------------------------------------------------- channels

def list_channels() -> list[dict[str, Any]]:
    out = []
    if not CHANNELS.exists():
        return out
    directories = [d for d in CHANNELS.iterdir() if d.is_dir()]
    def _order(directory: Path) -> tuple[int, str]:
        try:
            mode = str(((yaml.safe_load((directory / "channel.yaml").read_text()) or {}).get("content") or {}).get("mode") or "shorts")
        except Exception:  # noqa: BLE001
            mode = "shorts"
        return (0 if mode == "shorts" else 1, directory.name)
    for directory in sorted(directories, key=_order):
        if not directory.is_dir():
            continue
        channel_file = directory / "channel.yaml"
        if not channel_file.exists():
            continue
        try:
            out.append(load_channel(directory.name))
        except Exception as exc:  # noqa: BLE001 - a broken channel must not kill the app
            out.append({"slug": directory.name, "name": directory.name, "error": str(exc)})
    return out


def channel_dir(slug: str) -> Path:
    return CHANNELS / slug


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


@lru_cache(maxsize=32)
def load_channel(slug: str) -> dict[str, Any]:
    directory = channel_dir(slug)
    if not directory.exists():
        raise FileNotFoundError(f"unknown channel: {slug}")
    channel = _read_yaml(directory / "channel.yaml")
    channel.setdefault("slug", slug)
    channel.setdefault("name", slug.replace("-", " ").title())
    channel["brand"] = _read_yaml(directory / "brand.yaml")
    channel["voice"] = _read_yaml(directory / "voice.yaml")
    channel["domain"] = _read_yaml(directory / "domain.yaml")
    channel["templates"] = load_channel_templates(directory)
    channel["id"] = slug
    return channel


def refresh_channel(slug: str) -> dict[str, Any]:
    load_channel.cache_clear()
    return load_channel(slug)


def load_channel_templates(directory: Path) -> dict[str, Any]:
    """Channel-local templates override shared ones with the same id."""
    templates: dict[str, Any] = {}
    if TEMPLATES.exists():
        for path in sorted(TEMPLATES.glob("*.json")):
            data = _read_json(path)
            data.setdefault("id", path.stem)
            templates[path.stem] = data
    local = directory / "templates"
    if local.exists():
        for path in sorted(local.glob("*.json")):
            data = _read_json(path)
            data.setdefault("id", path.stem)
            templates[path.stem] = data
    return templates


def _read_json(path: Path):
    import json

    return json.loads(path.read_text())


def channel_palette(channel: dict[str, Any]) -> dict[str, str]:
    brand = channel.get("brand") or {}
    palette = brand.get("palette") or {}
    return {
        "bg": palette.get("bg", "#07080A"),
        "panel": palette.get("panel", "#101216"),
        "text": palette.get("text", "#F5F3EE"),
        "muted": palette.get("muted", "#8A8F98"),
        "accent": palette.get("accent", "#FF4D2E"),
        "accent2": palette.get("accent2", "#F2C14E"),
        "line": palette.get("line", "#23262D"),
    }


def project_dir(project: dict[str, Any]) -> Path:
    return PROJECTS / project["slug"]


def rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def abs_path(relative: str) -> Path:
    p = Path(relative)
    return p if p.is_absolute() else (ROOT / p)
