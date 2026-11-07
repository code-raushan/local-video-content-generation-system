"""Platform performance import and feature-level learning.

No scraping. Metrics arrive manually or as CSV, so the studio stays within each
platform's terms and the creator stays in control of what is shared.
"""
from __future__ import annotations

import csv
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any

from . import db
from .config import project_dir
from .util import read_json

METRICS = ("views", "three_sec_views", "watch_seconds", "avg_watch_pct",
           "likes", "comments", "shares", "saves", "follows")


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _pct(value: Any) -> float:
    """Accept 0.31 or 31 and store 31.0."""
    number = _num(value)
    return round(number * 100, 2) if 0 < number <= 1 else round(number, 2)


def resolve_project(value: str) -> dict[str, Any]:
    row = db.one("SELECT * FROM projects WHERE id=? OR slug=?", (value, value))
    if not row:
        raise KeyError(value)
    return row


def add(project_id: str, *, platform: str = "instagram", posted_at: str = "",
        views: int = 0, three_sec_views: int = 0, watch_seconds: float = 0.0,
        avg_watch_pct: float = 0.0, likes: int = 0, comments: int = 0,
        shares: int = 0, saves: int = 0, follows: int = 0, notes: str = "") -> dict[str, Any]:
    project = resolve_project(project_id)
    posted = posted_at or db.now()
    metrics = {
        "views": max(0, int(views)),
        "three_sec_views": max(0, int(three_sec_views)),
        "watch_seconds": max(0.0, float(watch_seconds)),
        "avg_watch_pct": _pct(avg_watch_pct),
        "likes": max(0, int(likes)),
        "comments": max(0, int(comments)),
        "shares": max(0, int(shares)),
        "saves": max(0, int(saves)),
        "follows": max(0, int(follows)),
    }
    db.execute(
        """INSERT INTO performance(project_id, platform, posted_at, views, three_sec_views,
             watch_seconds, avg_watch_pct, likes, comments, shares, saves, follows, notes, created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(project_id, platform, posted_at) DO UPDATE SET
             views=excluded.views, three_sec_views=excluded.three_sec_views,
             watch_seconds=excluded.watch_seconds, avg_watch_pct=excluded.avg_watch_pct,
             likes=excluded.likes, comments=excluded.comments, shares=excluded.shares,
             saves=excluded.saves, follows=excluded.follows, notes=excluded.notes""",
        (project["id"], platform or "instagram", posted, metrics["views"],
         metrics["three_sec_views"], metrics["watch_seconds"], metrics["avg_watch_pct"],
         metrics["likes"], metrics["comments"], metrics["shares"], metrics["saves"],
         metrics["follows"], notes, db.now()),
    )
    return {"ok": True, "project_id": project["id"], **metrics}


def import_csv(path: Path) -> dict[str, Any]:
    imported = 0
    errors: list[str] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for index, row in enumerate(csv.DictReader(handle), start=2):
            project_ref = (row.get("project_id") or row.get("project") or row.get("slug") or "").strip()
            if not project_ref:
                errors.append(f"line {index}: missing project_id")
                continue
            try:
                add(
                    project_ref,
                    platform=(row.get("platform") or "instagram").strip(),
                    posted_at=(row.get("posted_at") or "").strip(),
                    views=int(_num(row.get("views"))),
                    three_sec_views=int(_num(row.get("three_sec_views"))),
                    watch_seconds=_num(row.get("watch_seconds")),
                    avg_watch_pct=_num(row.get("avg_watch_pct")),
                    likes=int(_num(row.get("likes"))),
                    comments=int(_num(row.get("comments"))),
                    shares=int(_num(row.get("shares"))),
                    saves=int(_num(row.get("saves"))),
                    follows=int(_num(row.get("follows"))),
                    notes=(row.get("notes") or "").strip(),
                )
                imported += 1
            except Exception as exc:  # noqa: BLE001
                errors.append(f"line {index}: {exc}")
    return {"ok": not errors, "imported": imported, "errors": errors[:20]}


def list_rows(limit: int = 200) -> list[dict[str, Any]]:
    rows = db.query(
        """SELECT perf.*, p.title, p.channel, p.template, p.options_json
           FROM performance perf LEFT JOIN projects p ON p.id=perf.project_id
           ORDER BY perf.posted_at DESC, perf.id DESC LIMIT ?""",
        (limit,),
    )
    for row in rows:
        row["options"] = db.loads(row.pop("options_json", "{}"), {})
        row["three_sec_rate"] = round(
            (row["three_sec_views"] / row["views"]) * 100, 2
        ) if row["views"] else 0.0
        row["share_rate"] = round((row["shares"] / row["views"]) * 1000, 2) if row["views"] else 0.0
        row["save_rate"] = round((row["saves"] / row["views"]) * 1000, 2) if row["views"] else 0.0
        row["follow_rate"] = round((row["follows"] / row["views"]) * 1000, 2) if row["views"] else 0.0
    return rows


def _features(project: dict[str, Any]) -> dict[str, str]:
    directory = project_dir(project)
    plan = read_json(directory / "content_plan.json") or {}
    script = read_json(directory / "script.json") or {}
    storyboard = read_json(directory / "storyboard.json") or {}
    duration = float(script.get("estimated_seconds") or storyboard.get("total_duration") or 0)
    if duration <= 18:
        length = "punch (<=18s)"
    elif duration <= 26:
        length = "standard (19-26s)"
    elif duration <= 35:
        length = "deep (27-35s)"
    else:
        length = "long (36s+)"
    hook = (plan.get("hooks") or [{}])[0]
    return {
        "format": str(plan.get("format") or project.get("template") or "unknown"),
        "hook_type": str(hook.get("type") or "unknown"),
        "length": length,
        "caption_mode": str(storyboard.get("caption_mode") or "clean"),
        "hero_shots": str((db.loads(project.get("options_json"), {}) or {}).get("hero_shots", "1")),
    }


def _median(values: list[float]) -> float:
    return round(statistics.median(values), 2) if values else 0.0


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    views = [float(r["views"]) for r in rows if r["views"] > 0]
    metrics = {
        "n": len(rows),
        "views_median": _median(views),
        "three_sec_rate": _median([
            (r["three_sec_views"] / r["views"]) * 100 for r in rows if r["views"]
        ]),
        "avg_watch_pct": _median([float(r["avg_watch_pct"]) for r in rows]),
        "share_rate": _median([(r["shares"] / r["views"]) * 1000 for r in rows if r["views"]]),
        "save_rate": _median([(r["saves"] / r["views"]) * 1000 for r in rows if r["views"]]),
        "follow_rate": _median([(r["follows"] / r["views"]) * 1000 for r in rows if r["views"]]),
    }
    return metrics


def learn() -> dict[str, Any]:
    rows = db.query(
        """SELECT perf.*, p.id as pid, p.slug, p.channel, p.template, p.options_json
           FROM performance perf JOIN projects p ON p.id=perf.project_id
           ORDER BY perf.posted_at DESC"""
    )
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = {
        "format": {}, "hook_type": {}, "length": {}, "caption_mode": {},
    }
    for row in rows:
        project = {
            "id": row["pid"], "slug": row["slug"], "channel": row["channel"],
            "template": row["template"], "options_json": row["options_json"],
        }
        try:
            features = _features(project)
        except Exception:  # noqa: BLE001
            features = {"format": row["template"], "hook_type": "unknown",
                        "length": "unknown", "caption_mode": "unknown", "hero_shots": "1"}
        for key, value in features.items():
            if key == "hero_shots":
                continue
            grouped[key].setdefault(value, []).append(row)
    out: dict[str, Any] = {"total_posts": len(rows), "groups": {}}
    for dimension, groups in grouped.items():
        out["groups"][dimension] = [
            {"value": value, **_aggregate(items)}
            for value, items in sorted(groups.items(), key=lambda item: -len(item[1]))
        ]
    return out


def baseline() -> dict[str, Any]:
    rows = list_rows(500)
    if not rows:
        return {"posts": 0, "needs_baseline": True, "hint": "Import 10-20 reels before changing thresholds."}
    return {"posts": len(rows), "needs_baseline": len(rows) < 10, "summary": _aggregate(rows)}
