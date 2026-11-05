"""Research adapter.

Default (offline) behaviour is deliberately honest: it returns a structured angle with
`verified: false`, no invented statistics, and a note that tells the critic to stay
qualitative. When a search backend is configured, claims carry real source URLs.
"""
from __future__ import annotations

import os
import re
from typing import Any

import httpx

from . import llm
from .schemas import Brief, Claim


def config() -> dict[str, str]:
    return {
        "url": os.getenv("STUDIO_RESEARCH_URL", "https://api.parallel.ai/v1beta/search"),
        "api_key": os.getenv("STUDIO_RESEARCH_API_KEY", os.getenv("PARALLEL_API_KEY", "")),
    }


def available() -> bool:
    return bool(config()["api_key"])


def _queries(topic: str) -> list[str]:
    words = [w for w in re.findall(r"[a-zA-Z0-9]+", topic) if len(w) > 2]
    base = " ".join(words[:8])
    return [base, f"{base} explained", f"{base} data analysis"]


def _local_angle(topic: str) -> str:
    short = topic.strip().rstrip("?.")
    patterns = [
        f"The non-obvious mechanism behind {short}",
        f"What the standard story about {short} leaves out",
        f"The constraint that actually decides {short}",
        f"Why the obvious explanation for {short} is incomplete",
    ]
    seed = sum(ord(c) for c in short)
    return patterns[seed % len(patterns)]


def _summarise_with_llm(topic: str, excerpts: list[dict[str, Any]], channel: dict[str, Any]) -> Brief:
    payload = "\n\n".join(
        f"[{i+1}] {item.get('title', '')}\nURL: {item.get('url', '')}\n"
        + " ".join(item.get("excerpts", []))[:1400]
        for i, item in enumerate(excerpts[:6])
    )
    system = (
        "You are a research editor for a short-form video channel. Extract only claims that "
        "are explicitly supported by the supplied sources. Never invent numbers. Return JSON: "
        '{"angle": str, "summary": str, "claims": [{"text": str, "source": str, '
        '"confidence": "high"|"medium"|"low"}], "counterpoints": [str]}.'
    )
    user = f"Topic: {topic}\nChannel: {channel.get('name')} — {channel.get('positioning', '')}\n\nSources:\n{payload}"
    data = llm.json_chat(system, user, temperature=0.3, max_tokens=1800)
    def resolve_source(raw: str) -> str | None:
        raw = (raw or "").strip()
        if raw.startswith("http"):
            return raw
        match = re.search(r"\[(\d+)\]", raw) or re.match(r"^(\d+)$", raw)
        if match:
            index = int(match.group(1)) - 1
            if 0 <= index < len(excerpts):
                return str(excerpts[index].get("url") or "") or None
        for item in excerpts:
            url = str(item.get("url") or "")
            title = str(item.get("title") or "")
            if url and (title and title[:24].lower() in raw.lower()):
                return url
        return None

    claims = [
        Claim(
            text=str(c.get("text", "")).strip(),
            source=resolve_source(str(c.get("source", ""))),
            confidence=c.get("confidence", "low") if c.get("confidence") in
            ("high", "medium", "low") else "low",
        )
        for c in data.get("claims", [])
        if str(c.get("text", "")).strip()
    ]
    return Brief(
        topic=topic,
        angle=str(data.get("angle") or _local_angle(topic)),
        summary=str(data.get("summary") or ""),
        audience=channel.get("audience", ""),
        claims=claims,
        counterpoints=[str(x) for x in data.get("counterpoints", [])][:4],
        sources=[c.source for c in claims if c.source],
        verified=any(c.source for c in claims),
        generated_by="parallel+llm",
    )


def _local_brief(topic: str, channel: dict[str, Any], note: str | None = None) -> Brief:
    return Brief(
        topic=topic,
        angle=_local_angle(topic),
        summary=(
            "No research backend configured, so this brief stays deliberately qualitative. "
            "The script must avoid specific statistics, dates and named claims."
        ),
        audience=channel.get("audience", ""),
        claims=[],
        counterpoints=[],
        sources=[],
        notes=[note or "unverified: configure STUDIO_RESEARCH_API_KEY for sourced claims"],
        verified=False,
        generated_by="local",
    )


def gather(topic: str, channel: dict[str, Any]) -> Brief:
    cfg = config()
    if not cfg["api_key"]:
        return _local_brief(topic, channel)

    objective = (
        f"Find concrete, recent, verifiable facts about: {topic}. Prioritise primary sources, "
        "numbers with context, and one contrarian or under-reported angle."
    )
    body = {"objective": objective, "search_queries": _queries(topic), "max_results": 8}
    try:
        with httpx.Client(timeout=60) as client:
            response = client.post(
                cfg["url"], headers={"x-api-key": cfg["api_key"]}, json=body
            )
        response.raise_for_status()
        data = response.json()
        results = data.get("results") or data.get("data") or []
    except Exception as exc:  # noqa: BLE001
        return _local_brief(topic, channel, note=f"research failed: {exc}")

    if llm.available():
        try:
            brief = _summarise_with_llm(topic, results, channel)
            brief.notes.append(f"{len(results)} sources reviewed")
            return brief
        except Exception as exc:  # noqa: BLE001
            note = f"research summarisation failed: {exc}"
    else:
        note = "research summarisation skipped: no LLM configured"

    claims = []
    for item in results[:6]:
        excerpt = (item.get("excerpts") or [""])[0]
        text = re.sub(r"\s+", " ", excerpt).strip()[:320]
        if not text:
            continue
        claims.append(Claim(text=text, source=item.get("url"), confidence="medium"))
    return Brief(
        topic=topic,
        angle=_local_angle(topic),
        summary=" ".join(c.text for c in claims[:3])[:900],
        audience=channel.get("audience", ""),
        claims=claims,
        sources=[c.source for c in claims if c.source],
        notes=[note],
        verified=bool(claims),
        generated_by="parallel",
    )
