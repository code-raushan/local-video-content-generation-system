from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio import align, db, notify, pipeline, qc, writer
from studio.config import load_channel
from studio.schemas import Brief, QCItem, QCReport, StoryboardScene


def test_channels_are_data():
    tech = load_channel("tech-ai")
    money = load_channel("money")
    assert tech["name"] == "Signal / Noise"
    assert "contrarian" in tech["templates"]
    assert money["niche"] == "money_finance"
    assert tech["brand"]["palette"]["accent"].startswith("#")
    assert money["voice"]["backend"] == "kokoro"


def test_local_script_is_structured():
    channel = load_channel("tech-ai")
    template = channel["templates"]["contrarian"]
    brief = Brief(topic="Why Nvidia dominates AI infrastructure", angle="mechanism", summary="")
    script = writer._local_script(brief, channel, template, {"target_seconds": 28})
    assert 5 <= len(script.scenes) <= 8
    assert script.word_count >= 45
    for scene in script.scenes:
        assert scene.caption == scene.caption.upper()
        assert 1 <= len(scene.caption.split()) <= 4
        assert "{" not in scene.narration
    assert not any(ch.isdigit() for ch in " ".join(s.narration for s in script.scenes))


def test_content_plan_and_score_without_llm():
    channel = load_channel("tech-ai")
    template = channel["templates"]["what_if"]
    brief = Brief(topic="Why AI agents get worse when you give them more tools", angle="mechanism", summary="")
    plan = writer.plan_content(brief, channel, template, {"target_seconds": 24, "use_llm": False})
    assert plan.format == "what_if"
    assert len(plan.hooks) >= 5
    assert len(plan.retention) >= 4
    assert len(plan.shots) >= 5
    assert plan.promise and plan.payoff and plan.loop_line
    script = writer.write_script(brief, channel, template, {"target_seconds": 24, "use_llm": False}, plan=plan)
    assert script.scenes[0].narration == plan.hooks[0].text
    score = writer.score_content(script, plan, brief, channel, {"target_seconds": 24, "content_critic": False})
    assert 0 <= score.total <= 100
    assert {d.id for d in score.dimensions} >= {"hook", "retention", "loop", "claims"}


def test_hero_safe_local_script_uses_wide_shot():
    channel = load_channel("money")
    template = channel["templates"]["mechanism"]
    brief = Brief(topic="Why private credit is replacing bank loans", angle="mechanism", summary="")
    script = writer._local_script(brief, channel, template, {
        "target_seconds": 28, "hero_safe": True,
    })
    assert pipeline._hero_safe_visual(script.scenes[0].visual)
    assert pipeline._hero_safe_visual("Wide empty data center aisle at night")
    assert not pipeline._hero_safe_visual("Careful hands sort documents under a lamp")
    assert not pipeline._hero_safe_visual("Macro close-up of a server rack interior")


def test_ltx_i2v_prompt_is_a_positive_single_take():
    scene = StoryboardScene(
        id="scene_01", index=0, start=0, duration=5, narration="x", caption="X",
        video_subject="wide empty marble bank lobby at dusk, no people",
        motion_prompt="slow cinematic push in",
    )
    prompt = pipeline._ltx_i2v_prompt(scene, hero_safe=True)
    assert "wide architectural or landscape" in prompt.lower()
    assert "one continuous take" in prompt.lower()
    assert "no people" not in prompt.lower()
    assert prompt.count(".") >= 5


def test_caption_overlap_guard():
    overlap, offenders = qc._caption_overlap([
        {"id": "a", "start": 0, "duration": 2, "caption": "A"},
        {"id": "b", "start": 1.9, "duration": 2, "caption": "B"},
    ])
    assert overlap >= 0.1
    assert offenders
    assert qc._caption_overlap([
        {"id": "a", "start": 0, "duration": 2, "caption": "A"},
        {"id": "b", "start": 2, "duration": 2, "caption": "B"},
    ]) == (0.0, [])


def test_qc_blocks_critical_warns_but_not_softness():
    report = QCReport(items=[
        QCItem(id="loop", label="Loop", status="warn"),
        QCItem(id="sharpness", label="Scene detail", status="warn"),
    ])
    assert [item.id for item in qc.blocking_issues(report)] == ["loop"]
    report.items.append(QCItem(id="codec", label="Codec", status="fail"))
    assert {item.id for item in qc.blocking_issues(report)} == {"loop", "codec"}


def test_ltx_frames_are_adaptive():
    assert pipeline._ltx_frames(3.2) == 81
    assert pipeline._ltx_frames(4.2) == 97
    assert pipeline._ltx_frames(5.2) == 121


def test_telegram_callback_parser():
    assert notify.parse_callback("gate|abc123|a|approve") == ("abc123", "a", "approved")
    assert notify.parse_callback("gate|abc123|b|reject") == ("abc123", "b", "rejected")
    assert notify.parse_callback("gate|abc123|c|approve") is None
    assert notify.parse_callback("bad") is None


def test_hook_scoring_prefers_specific():
    generic = "AI is changing everything in many ways"
    specific = "Almost every take on Nvidia's moat stops one question too early."
    assert writer.score_hook(specific, "Nvidia") > writer.score_hook(generic, "AI")


def test_capacity_retry_delay():
    from studio import llm

    slow = llm._retry_delay(RuntimeError("prefill_cap_refused: cell is at capacity; retry after 30 s"), 0)
    fast = llm._retry_delay(RuntimeError("connection reset"), 0)
    assert slow >= 30
    assert fast < 5


def test_alignment_covers_scene():
    words = ["This", "is", "a", "test", "sentence."]
    out = align.align_scene(words, 2.0, 5.0)
    assert len(out) == 5
    assert out[0]["start"] == pytest.approx(2.0, abs=0.01)
    assert out[-1]["end"] <= 4.95
    assert all(out[i]["end"] <= out[i + 1]["start"] + 0.001 for i in range(len(out) - 1))


def test_project_jobs_and_revision(monkeypatch):
    db.init_db()
    monkeypatch.setattr(pipeline.RUNNER, "enqueue", lambda *_: None)
    project = pipeline.create_project("tech-ai", "A test idea about inference costs")
    assert project["status"] == "draft"
    jobs = db.query("SELECT * FROM jobs WHERE project_id=?", (project["id"],))
    assert len(jobs) == len(pipeline.STAGES)
    assert jobs[0]["stage"] == "research"

    pipeline.revise(project["id"], "script", "sharper")
    row = db.one("SELECT status FROM projects WHERE id=?", (project["id"],))
    assert row["status"] == "queued"
    research_job = db.one(
        "SELECT status FROM jobs WHERE project_id=? AND stage='research'", (project["id"],)
    )
    assert research_job["status"] == "pending"


def test_versioned_storyboard_roundtrip(tmp_path: Path):
    storyboard = {
        "title": "Test",
        "hook": "A hook",
        "channel": "tech-ai",
        "template": "contrarian",
        "total_duration": 3.0,
        "scenes": [{
            "id": "scene_01", "index": 0, "start": 0, "duration": 3.0,
            "narration": "hello", "caption": "HELLO", "words": [],
        }],
    }
    from studio.schemas import Storyboard

    parsed = Storyboard.model_validate(storyboard)
    assert parsed.hook == "A hook"
    path = tmp_path / "sb.json"
    path.write_text(json.dumps(parsed.model_dump()))
    assert json.loads(path.read_text())["scenes"][0]["caption"] == "HELLO"
