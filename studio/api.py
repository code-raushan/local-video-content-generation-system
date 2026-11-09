"""FastAPI app: JSON API + built studio UI."""
from __future__ import annotations

import base64
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import automation, db, hooks, ideas, models, notify, performance, pipeline
from . import channels as channel_config
from .config import (
    ROOT,
    VAR,
    WEB_DIST,
    list_channels,
    load_channel,
    save_settings,
    settings,
)
from .util import available_ram_gb, free_gb, read_json

app = FastAPI(title="Local Reels Studio", version="0.2.0")


@app.middleware("http")
async def studio_auth(request: Request, call_next):
    """Optional HTTP Basic auth for remote/Tailscale access.

    Local use stays open when STUDIO_WEB_USER/PASSWORD are unset. Set both in
    `.env` before exposing the studio beyond localhost.
    """
    user = os.getenv("STUDIO_WEB_USER", "")
    password = os.getenv("STUDIO_WEB_PASSWORD", "")
    if not (user and password) or request.method == "OPTIONS":
        return await call_next(request)
    header = request.headers.get("authorization", "")
    if not header.startswith("Basic "):
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Studio"'})
    try:
        decoded = base64.b64decode(header[6:]).decode("utf-8")
        supplied_user, _, supplied_password = decoded.partition(":")
    except Exception:  # noqa: BLE001
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Studio"'})
    if not (
        secrets.compare_digest(supplied_user, user)
        and secrets.compare_digest(supplied_password, password)
    ):
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Studio"'})
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    db.sync_channels()
    pipeline.RUNNER.start()
    automation.start_scheduler()
    notify.start_poller()
    # Resume anything that was queued before a restart.
    for row in db.query("SELECT id FROM projects WHERE status='queued' ORDER BY created_at"):
        pipeline.RUNNER.enqueue(row["id"])


class NewProject(BaseModel):
    channel: str
    idea: str
    template: str | None = None
    options: dict[str, Any] = {}
    start: bool = True


class Approval(BaseModel):
    gate: str
    decision: str = "approved"
    feedback: str = ""


class Revision(BaseModel):
    scope: str = "script"
    feedback: str = ""


class SettingsPatch(BaseModel):
    data: dict[str, Any]


class NewChannel(BaseModel):
    name: str
    slug: str | None = None
    source: str = "tech-ai"
    niche: str = ""
    positioning: str = ""
    audience: str = ""
    tone: str = ""
    point_of_view: str = ""
    accent: str = ""
    handle: str = ""
    mode: str = "shorts"


class PerformanceIn(BaseModel):
    project_id: str
    platform: str = "instagram"
    posted_at: str = ""
    views: int = 0
    three_sec_views: int = 0
    watch_seconds: float = 0.0
    avg_watch_pct: float = 0.0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    follows: int = 0
    notes: str = ""


@app.get("/api/health")
def health() -> dict[str, Any]:
    current = pipeline.RUNNER._current  # noqa: SLF001 - intentional status probe
    return {
        "ok": True,
        "version": app.version,
        "time": db.now(),
        "backends": settings()["backends"],
        "runner": {
            "current": current,
            "queued": pipeline.RUNNER.queue.qsize(),
            "paused": pipeline.RUNNER.paused,
        },
        "notifications": notify.status(),
        "system": {
            "free_gb": round(free_gb(), 1),
            "available_ram_gb": round(available_ram_gb(), 1),
            "remotion": (ROOT / "renderer/node_modules/.bin/remotion").exists(),
            "ffmpeg": (ROOT / "var").exists(),
        },
    }


@app.get("/api/telemetry")
def telemetry() -> dict[str, Any]:
    return pipeline.telemetry()


@app.get("/api/performance")
def performance_overview() -> dict[str, Any]:
    return {
        "rows": performance.list_rows(),
        "baseline": performance.baseline(),
        "learn": performance.learn(),
    }


@app.post("/api/performance")
def add_performance(body: PerformanceIn) -> dict[str, Any]:
    try:
        return performance.add(
            body.project_id, platform=body.platform, posted_at=body.posted_at,
            views=body.views, three_sec_views=body.three_sec_views,
            watch_seconds=body.watch_seconds, avg_watch_pct=body.avg_watch_pct,
            likes=body.likes, comments=body.comments, shares=body.shares,
            saves=body.saves, follows=body.follows, notes=body.notes,
        )
    except KeyError:
        raise HTTPException(404, "unknown project") from None


@app.get("/api/models")
def model_status() -> dict[str, Any]:
    return models.status()


@app.post("/api/models/{model_id}/install")
def install_model(model_id: str) -> dict[str, Any]:
    try:
        return models.start_install(model_id)
    except KeyError:
        raise HTTPException(404, "unknown model") from None
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/channels")
def channels() -> list[dict[str, Any]]:
    out = []
    for channel in list_channels():
        out.append({
            "slug": channel["slug"],
            "name": channel.get("name"),
            "niche": channel.get("niche"),
            "positioning": channel.get("positioning"),
            "audience": channel.get("audience"),
            "tone": channel.get("tone"),
            "palette": channel.get("brand", {}).get("palette"),
            "handle": channel.get("brand", {}).get("handle"),
            "templates": [
                {"id": key, "name": value.get("name", key), "description": value.get("description", "")}
                for key, value in (channel.get("templates") or {}).items()
                if not (channel.get("defaults", {}).get("template_pool"))
                or key in channel["defaults"]["template_pool"]
            ],
            "defaults": channel.get("defaults"),
            "content": channel.get("content"),
            "autonomy": channel.get("autonomy"),
            "error": channel.get("error"),
        })
    return out


@app.post("/api/channels")
def create_channel(body: NewChannel) -> dict[str, Any]:
    try:
        channel = channel_config.create_channel(
            body.name, slug=body.slug, source=body.source, niche=body.niche,
            positioning=body.positioning, audience=body.audience, tone=body.tone,
            point_of_view=body.point_of_view, accent=body.accent, handle=body.handle,
            mode=body.mode,
        )
    except FileExistsError as exc:
        raise HTTPException(409, str(exc)) from None
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from None
    return {
        "slug": channel["slug"], "name": channel.get("name"),
        "niche": channel.get("niche"), "positioning": channel.get("positioning"),
        "audience": channel.get("audience"), "tone": channel.get("tone"),
        "palette": channel.get("brand", {}).get("palette"),
        "handle": channel.get("brand", {}).get("handle"),
        "templates": [
            {"id": key, "name": value.get("name", key), "description": value.get("description", "")}
            for key, value in (channel.get("templates") or {}).items()
            if not (channel.get("defaults", {}).get("template_pool"))
            or key in channel["defaults"]["template_pool"]
        ],
        "defaults": channel.get("defaults"),
        "content": channel.get("content"),
    }


@app.get("/api/channels/{slug}")
def channel_detail(slug: str) -> dict[str, Any]:
    try:
        return load_channel(slug)
    except FileNotFoundError:
        raise HTTPException(404, "unknown channel") from None


@app.get("/api/calendar")
def calendar(channel: str, days: int = 7, start: str | None = None,
             refresh: bool = False) -> dict[str, Any]:
    from datetime import date, timedelta

    try:
        load_channel(channel)
    except FileNotFoundError:
        raise HTTPException(404, "unknown channel") from None
    count = max(1, min(days, 14))
    try:
        first = date.fromisoformat(start) if start else date.today()
    except ValueError:
        raise HTTPException(400, "start must be YYYY-MM-DD") from None

    cache_dir = VAR / "calendar"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{channel}-{count}-{first.isoformat()}.json"
    if cache_path.exists() and not refresh:
        try:
            cached = json.loads(cache_path.read_text())
            if cached.get("start_date") == first.isoformat() and cached.get("ideas"):
                return cached
        except Exception:  # noqa: BLE001
            pass

    items = ideas.generate(channel, count)
    for index, item in enumerate(items):
        item["date"] = (first + timedelta(days=index)).isoformat()
    payload = {
        "channel": channel,
        "start_date": first.isoformat(),
        "days": count,
        "ideas": items,
    }
    cache_path.write_text(json.dumps(payload, indent=2, sort_keys=True))
    return payload


@app.get("/api/ideas")
def generate_ideas(channel: str, n: int = 6) -> dict[str, Any]:
    try:
        load_channel(channel)
    except FileNotFoundError:
        raise HTTPException(404, "unknown channel") from None
    return {"ideas": ideas.generate(channel, min(n, 12))}


@app.get("/api/projects")
def projects(channel: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    sql = "SELECT * FROM projects"
    params: list[Any] = []
    if channel:
        sql += " WHERE channel=?"
        params.append(channel)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    rows = db.query(sql, params)
    out = []
    for row in rows:
        payload = db.project_payload(row)
        jobs = payload.pop("jobs", [])
        artifacts = payload.pop("artifacts", [])
        payload["stage"] = next(
            (j["stage"] for j in jobs if j["status"] == "running"), payload.get("stage")
        )
        payload["progress"] = round(
            sum(j["progress"] for j in jobs) / max(1, len(jobs)), 2
        )
        payload["final"] = next(
            (a["path"] for a in artifacts if a["stage"] == "master" and a["kind"] == "final"), None
        )
        payload["cover"] = next(
            (a["path"] for a in artifacts if a["kind"] == "cover"), None
        )
        payload["thumb"] = _first_thumb(artifacts)
        payload["mode"] = _channel_mode(payload["channel"])
        out.append(payload)
    return out


def _channel_mode(slug: str) -> str:
    try:
        content = load_channel(slug).get("content") or {}
    except Exception:  # noqa: BLE001
        return "shorts"
    return "longform" if str(content.get("mode") or "").lower() == "longform" else "shorts"


def _first_thumb(artifacts: list[dict[str, Any]]) -> str | None:
    for artifact in artifacts:
        if artifact["kind"] == "still":
            return artifact["path"]
    return None


@app.post("/api/projects")
def create_project(body: NewProject) -> dict[str, Any]:
    try:
        load_channel(body.channel)
    except FileNotFoundError:
        raise HTTPException(400, f"unknown channel: {body.channel}") from None
    if not body.idea.strip():
        raise HTTPException(400, "idea is required")
    project = pipeline.create_project(body.channel, body.idea, body.template, body.options)
    if body.start:
        pipeline.RUNNER.enqueue(project["id"])
    return pipeline.project_status(project["id"])


@app.get("/api/projects/{project_id}")
def project_detail(project_id: str) -> dict[str, Any]:
    try:
        payload = pipeline.project_status(project_id)
    except KeyError:
        raise HTTPException(404, "unknown project") from None
    directory = ROOT / "projects" / payload["slug"]
    payload["qc"] = read_json(directory / "qc.json")
    payload["review"] = read_json(directory / "review.json")
    payload["brief"] = read_json(directory / "brief.json")
    payload["script"] = read_json(directory / "script.json")
    payload["content_plan"] = read_json(directory / "content_plan.json")
    payload["content_score"] = read_json(directory / "content_score.json")
    payload["storyboard"] = read_json(directory / "storyboard.json")
    payload["mode"] = _channel_mode(payload["channel"])
    payload["chapters"] = [
        {"stage": stage, "label": label, "order": i}
        for i, (stage, label) in enumerate(pipeline.STAGES)
    ]
    return payload


@app.get("/api/projects/{project_id}/events")
def project_events(project_id: str, after: int = 0, limit: int = 400) -> dict[str, Any]:
    rows = db.query(
        "SELECT * FROM events WHERE project_id=? AND id>? ORDER BY id ASC LIMIT ?",
        (project_id, after, limit),
    )
    return {"events": rows, "last": rows[-1]["id"] if rows else after}


@app.post("/api/projects/{project_id}/approve")
def approve(project_id: str, body: Approval) -> dict[str, Any]:
    try:
        project = pipeline.approve(project_id, body.gate, body.decision, body.feedback)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc
    return pipeline.project_status(project["id"])


@app.post("/api/projects/{project_id}/revise")
def revise(project_id: str, body: Revision) -> dict[str, Any]:
    try:
        project = pipeline.revise(project_id, body.scope, body.feedback)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc
    return pipeline.project_status(project["id"])


@app.post("/api/projects/{project_id}/hook-test")
def hook_test(project_id: str, limit: int = 3) -> dict[str, Any]:
    try:
        return hooks.render_variants(project_id, limit=limit)
    except KeyError:
        raise HTTPException(404, "unknown project") from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"hook render failed: {exc}") from exc


@app.post("/api/projects/{project_id}/resume")
def resume(project_id: str) -> dict[str, Any]:
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if not project:
        raise HTTPException(404, "unknown project")
    db.execute("UPDATE projects SET status='queued', updated_at=? WHERE id=?",
               (db.now(), project_id))
    pipeline.RUNNER.enqueue(project_id)
    return pipeline.project_status(project_id)


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, Any]:
    project = db.one("SELECT * FROM projects WHERE id=?", (project_id,))
    if not project:
        raise HTTPException(404, "unknown project")
    import shutil

    shutil.rmtree(ROOT / "projects" / project["slug"], ignore_errors=True)
    for table in ("jobs", "artifacts", "versions", "events", "approvals"):
        db.execute(f"DELETE FROM {table} WHERE project_id=?", (project_id,))
    db.execute("DELETE FROM projects WHERE id=?", (project_id,))
    return {"ok": True}


@app.api_route("/api/file", methods=["GET", "HEAD"])
def get_file(path: str = Query(...)) -> FileResponse:
    candidate = (ROOT / path).resolve()
    projects_root = (ROOT / "projects").resolve()
    if not str(candidate).startswith(str(projects_root)):
        raise HTTPException(403, "outside project storage")
    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(candidate)


@app.api_route("/api/projects/{project_id}/download", methods=["GET", "HEAD"])
def download(project_id: str) -> FileResponse:
    row = db.one(
        "SELECT path FROM artifacts WHERE project_id=? AND stage='master' AND kind='final' "
        "ORDER BY id DESC LIMIT 1", (project_id,)
    )
    if not row:
        raise HTTPException(404, "final render not ready")
    path = ROOT / row["path"]
    if not path.exists():
        raise HTTPException(404, "file missing")
    # HEAD must succeed too: Safari and some download managers probe it first.
    # A named file also avoids saving every export as the generic "final.mp4".
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"{project_id}.mp4",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return settings()


@app.put("/api/settings")
def put_settings(body: SettingsPatch) -> dict[str, Any]:
    save_settings(body.data)
    notify.start_poller()
    return settings()


@app.post("/api/system/pause")
def pause() -> dict[str, Any]:
    pipeline.RUNNER.paused = True
    return {"paused": True}


@app.post("/api/system/resume")
def unpause() -> dict[str, Any]:
    pipeline.RUNNER.paused = False
    return {"paused": False}


@app.get("/api/system/bench")
def bench_results() -> dict[str, Any]:
    out = {}
    for path in sorted((ROOT / "var" / "bench").glob("*.json")):
        out[path.stem] = read_json(path)
    return out


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    icon = WEB_DIST / "favicon.svg"
    if icon.exists():
        return FileResponse(icon, media_type="image/svg+xml")
    raise HTTPException(404, "favicon missing")


if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")
else:
    @app.get("/")
    def dev_hint() -> JSONResponse:
        return JSONResponse({
            "message": "Studio UI not built. Run `cd web && pnpm install && pnpm build`, "
                       "or use the Vite dev server on :5173.",
            "api": "/docs",
        })
