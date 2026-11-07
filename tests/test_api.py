from __future__ import annotations

from fastapi.testclient import TestClient

from studio import db, pipeline


def setup_module() -> None:
    db.init_db()
    pipeline.RUNNER.start = lambda: None  # type: ignore[method-assign]
    pipeline.RUNNER.enqueue = lambda *_: None  # type: ignore[method-assign]


def _client() -> TestClient:
    from studio.api import app

    return TestClient(app)


def test_health_and_channels():
    with _client() as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["ok"] is True
        channels = client.get("/api/channels").json()
        assert {c["slug"] for c in channels} >= {"tech-ai", "money"}
        tech = next(c for c in channels if c["slug"] == "tech-ai")
        assert "what_if" in {t["id"] for t in tech["templates"]}
        performance = client.get("/api/performance")
        assert performance.status_code == 200
        assert "baseline" in performance.json()
        calendar = client.get("/api/calendar?channel=tech-ai&days=1")
        assert calendar.status_code == 200
        assert len(calendar.json()["ideas"]) == 1


def test_create_review_and_revise():
    with _client() as client:
        response = client.post("/api/projects", json={
            "channel": "tech-ai",
            "idea": "Why inference margins collapse",
            "template": "contrarian",
            "options": {"target_seconds": 25},
        })
        assert response.status_code == 200, response.text
        project = response.json()
        pid = project["id"]
        assert len(project["jobs"]) == len(pipeline.STAGES)

        detail = client.get(f"/api/projects/{pid}")
        assert detail.status_code == 200
        assert detail.json()["title"].startswith("Why inference")

        approved = client.post(f"/api/projects/{pid}/approve", json={
            "gate": "a", "decision": "rejected", "feedback": "too generic",
        })
        assert approved.status_code == 200
        assert approved.json()["status"] == "rejected"

        revised = client.post(f"/api/projects/{pid}/revise", json={
            "scope": "script", "feedback": "sharper hook",
        })
        assert revised.status_code == 200
        assert revised.json()["status"] == "queued"

        ideas = client.get("/api/ideas?channel=tech-ai&n=2")
        assert ideas.status_code == 200
        assert len(ideas.json()["ideas"]) == 2


def test_optional_basic_auth(monkeypatch):
    monkeypatch.setenv("STUDIO_WEB_USER", "studio")
    monkeypatch.setenv("STUDIO_WEB_PASSWORD", "secret")
    with _client() as client:
        assert client.get("/api/health").status_code == 401
        assert client.get("/api/health", auth=("studio", "wrong")).status_code == 401
        ok = client.get("/api/health", auth=("studio", "secret"))
        assert ok.status_code == 200


def test_file_endpoint_blocks_traversal():
    with _client() as client:
        response = client.get("/api/file?path=../../etc/passwd")
        assert response.status_code == 403
