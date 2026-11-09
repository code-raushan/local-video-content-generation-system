"""Pydantic contracts passed between stages and to the renderer/UI."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class Claim(BaseModel):
    text: str
    source: str | None = None
    confidence: Literal["high", "medium", "low", "unverified"] = "unverified"


class Brief(BaseModel):
    topic: str
    angle: str
    summary: str
    audience: str = ""
    claims: list[Claim] = Field(default_factory=list)
    counterpoints: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    verified: bool = False
    generated_by: str = "local"

    @property
    def usable_claims(self) -> list[Claim]:
        return [c for c in self.claims if c.confidence in ("high", "medium") and c.source]


class Hook(BaseModel):
    text: str
    score: float = 0.0
    rationale: str = ""


class ScriptScene(BaseModel):
    id: str
    narration: str
    caption: str
    visual: str
    visual_type: Literal["still", "ai_video"] = "still"
    motion_prompt: str = "slow cinematic push in"
    beat: str = ""
    chapter: str = ""
    chapter_title: str = ""
    visual_mode: str = "archive"
    callouts: list[str] = Field(default_factory=list)


class Script(BaseModel):
    title: str
    hook: str
    hooks: list[Hook] = Field(default_factory=list)
    hook_score: float = 0.0
    thesis: str = ""
    cta: str = ""
    scenes: list[ScriptScene]
    word_count: int = 0
    estimated_seconds: float = 0.0
    generated_by: str = "local"
    critique: dict[str, Any] = Field(default_factory=dict)


class SceneWord(BaseModel):
    word: str
    start: float
    end: float


class StoryboardScene(BaseModel):
    id: str
    index: int
    start: float
    duration: float
    narration: str
    caption: str
    beat: str = ""
    visual_type: Literal["still", "ai_video"] = "still"
    image_prompt: str = ""
    video_prompt: str = ""
    video_subject: str = ""
    motion_prompt: str = "slow cinematic push in"
    transition: Literal["cut", "fade", "wipe", "zoom"] = "fade"
    chapter: str = ""
    chapter_title: str = ""
    visual_mode: str = "archive"
    callouts: list[str] = Field(default_factory=list)
    shot_size: str = "medium"
    camera_move: str = "static"
    purpose: str = ""
    pattern_interrupt: str = "none"
    words: list[SceneWord] = Field(default_factory=list)
    image: str | None = None
    image_b: str | None = None
    clip: str | None = None
    thumb: str | None = None


class Storyboard(BaseModel):
    title: str
    hook: str = ""
    channel: str
    template: str
    width: int = 1080
    height: int = 1920
    fps: int = 30
    total_duration: float = 0.0
    hero_safe: bool = False
    caption_mode: str = "clean"
    mode: str = "shorts"
    scenes: list[StoryboardScene]
    audio: dict[str, Any] = Field(default_factory=dict)
    brand: dict[str, Any] = Field(default_factory=dict)
    generated_by: str = "local"


class QCItem(BaseModel):
    id: str
    label: str
    status: Literal["pass", "warn", "fail"]
    detail: str = ""
    value: str | None = None


class QCReport(BaseModel):
    passed: bool = False
    score: int = 0
    items: list[QCItem] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    generated_at: str = ""


class HookVariant(BaseModel):
    text: str
    spoken: str = ""
    type: str = "statement"
    on_screen: str = ""
    first_frame: str = ""
    scores: dict[str, float] = Field(default_factory=dict)
    score: float = 0.0
    rationale: str = ""


class RetentionBeat(BaseModel):
    at: float
    purpose: str
    viewer_question: str = ""
    new_information: str = ""
    visual_change: str = ""
    audio_change: str = ""


class ShotPlan(BaseModel):
    scene_id: str
    shot_size: str = "medium"
    camera_move: str = "static"
    subject: str = ""
    purpose: str = ""
    lighting: str = ""
    pattern_interrupt: str = "none"


class ContentPlan(BaseModel):
    format: str = "contrarian"
    audience: str = ""
    promise: str = ""
    tension: str = ""
    open_loop: str = ""
    payoff: str = ""
    loop_line: str = ""
    share_trigger: str = ""
    save_trigger: str = ""
    comment_prompt: str = ""
    tone: str = ""
    hooks: list[HookVariant] = Field(default_factory=list)
    retention: list[RetentionBeat] = Field(default_factory=list)
    shots: list[ShotPlan] = Field(default_factory=list)
    claim_notes: list[str] = Field(default_factory=list)
    generated_by: str = "local"


class ScoreDimension(BaseModel):
    id: str
    label: str
    score: float
    max_score: float = 10.0
    note: str = ""


class ContentScore(BaseModel):
    total: int = 0
    dimensions: list[ScoreDimension] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    fixes: list[str] = Field(default_factory=list)
    passed: bool = False
    generated_by: str = "local"
