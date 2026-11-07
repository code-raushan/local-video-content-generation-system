"""SQLite persistence. Single process, WAL, guarded by a re-entrant lock."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import os

from .config import VAR, ensure_dirs

DB_PATH = Path(os.getenv("STUDIO_DB") or (VAR / "studio.db"))

_LOCK = threading.RLock()
_CONN: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels(
  slug TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  config_json TEXT NOT NULL DEFAULT '{}',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects(
  id TEXT PRIMARY KEY,
  slug TEXT UNIQUE NOT NULL,
  channel TEXT NOT NULL,
  title TEXT NOT NULL,
  idea TEXT NOT NULL,
  template TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft',
  stage TEXT,
  options_json TEXT NOT NULL DEFAULT '{}',
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT
);

CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  stage TEXT NOT NULL,
  seq INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  progress REAL NOT NULL DEFAULT 0,
  message TEXT NOT NULL DEFAULT '',
  started_at TEXT,
  ended_at TEXT,
  error TEXT,
  UNIQUE(project_id, stage)
);
CREATE INDEX IF NOT EXISTS idx_jobs_project ON jobs(project_id, seq);

CREATE TABLE IF NOT EXISTS artifacts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  stage TEXT NOT NULL,
  scene_id TEXT,
  kind TEXT NOT NULL,
  path TEXT NOT NULL,
  meta_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  UNIQUE(project_id, stage, scene_id, kind)
);
CREATE INDEX IF NOT EXISTS idx_artifacts_project ON artifacts(project_id, stage);

CREATE TABLE IF NOT EXISTS versions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  n INTEGER NOT NULL,
  script_json TEXT NOT NULL DEFAULT '{}',
  storyboard_json TEXT NOT NULL DEFAULT '{}',
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  ts TEXT NOT NULL,
  level TEXT NOT NULL DEFAULT 'info',
  stage TEXT,
  message TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_project ON events(project_id, id);

CREATE TABLE IF NOT EXISTS approvals(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  gate TEXT NOT NULL,
  status TEXT NOT NULL,
  feedback TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL,
  project_id TEXT,
  scope TEXT NOT NULL,
  instruction TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS performance(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  platform TEXT NOT NULL DEFAULT 'instagram',
  posted_at TEXT NOT NULL,
  views INTEGER NOT NULL DEFAULT 0,
  three_sec_views INTEGER NOT NULL DEFAULT 0,
  watch_seconds REAL NOT NULL DEFAULT 0,
  avg_watch_pct REAL NOT NULL DEFAULT 0,
  likes INTEGER NOT NULL DEFAULT 0,
  comments INTEGER NOT NULL DEFAULT 0,
  shares INTEGER NOT NULL DEFAULT 0,
  saves INTEGER NOT NULL DEFAULT 0,
  follows INTEGER NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  UNIQUE(project_id, platform, posted_at)
);
CREATE INDEX IF NOT EXISTS idx_performance_project ON performance(project_id, posted_at);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def connection() -> sqlite3.Connection:
    global _CONN
    with _LOCK:
        if _CONN is None:
            ensure_dirs()
            _CONN = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
            _CONN.row_factory = sqlite3.Row
            _CONN.execute("PRAGMA journal_mode=WAL")
            _CONN.execute("PRAGMA synchronous=NORMAL")
            _CONN.execute("PRAGMA foreign_keys=ON")
        return _CONN


def init_db() -> None:
    with _LOCK:
        c = connection()
        c.executescript(SCHEMA)
        c.commit()


@contextmanager
def tx():
    with _LOCK:
        c = connection()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    with tx() as c:
        cur = c.execute(sql, tuple(params))
        return int(cur.lastrowid or 0)


def executemany(sql: str, rows: Iterable[Iterable[Any]]) -> None:
    with tx() as c:
        c.executemany(sql, [tuple(r) for r in rows])


def query(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    with _LOCK:
        rows = connection().execute(sql, tuple(params)).fetchall()
    return [dict(r) for r in rows]


def one(sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def scalar(sql: str, params: Iterable[Any] = ()) -> Any:
    with _LOCK:
        row = connection().execute(sql, tuple(params)).fetchone()
    return row[0] if row else None


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def loads(value: str | None, default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


# ------------------------------------------------------------------ channels mirror

def sync_channels() -> None:
    from .config import list_channels

    ts = now()
    for channel in list_channels():
        execute(
            """INSERT INTO channels(slug, name, config_json, updated_at)
               VALUES(?,?,?,?)
               ON CONFLICT(slug) DO UPDATE SET
                 name=excluded.name, config_json=excluded.config_json, updated_at=excluded.updated_at""",
            (channel["slug"], channel.get("name", channel["slug"]), dumps(channel), ts),
        )


# ------------------------------------------------------------------ events

def add_event(project_id: str, stage: str | None, message: str, level: str = "info") -> None:
    execute(
        "INSERT INTO events(project_id, ts, level, stage, message) VALUES(?,?,?,?,?)",
        (project_id, now(), level, stage, message),
    )


def project_payload(project: dict[str, Any]) -> dict[str, Any]:
    """Hydrate a project row for the API/UI."""
    pid = project["id"]
    project = dict(project)
    project["options"] = loads(project.pop("options_json", "{}"), {})
    project["jobs"] = query("SELECT * FROM jobs WHERE project_id=? ORDER BY seq", (pid,))
    project["artifacts"] = query(
        "SELECT * FROM artifacts WHERE project_id=? ORDER BY id", (pid,)
    )
    for artifact in project["artifacts"]:
        artifact["meta"] = loads(artifact.pop("meta_json", "{}"), {})
    project["approvals"] = query(
        "SELECT * FROM approvals WHERE project_id=? ORDER BY id", (pid,)
    )
    project["latest_version"] = one(
        "SELECT * FROM versions WHERE project_id=? ORDER BY n DESC LIMIT 1", (pid,)
    )
    if project["latest_version"]:
        project["latest_version"]["script"] = loads(
            project["latest_version"].pop("script_json", "{}"), {}
        )
        project["latest_version"]["storyboard"] = loads(
            project["latest_version"].pop("storyboard_json", "{}"), {}
        )
    return project


def artifact_path(project_id: str, stage: str, scene_id: str | None = None,
                  kind: str | None = None) -> Path | None:
    sql = "SELECT path FROM artifacts WHERE project_id=? AND stage=?"
    params: list[Any] = [project_id, stage]
    if scene_id is not None:
        sql += " AND scene_id=?"
        params.append(scene_id)
    if kind is not None:
        sql += " AND kind=?"
        params.append(kind)
    sql += " ORDER BY id DESC LIMIT 1"
    row = one(sql, params)
    return Path(row["path"]) if row else None
