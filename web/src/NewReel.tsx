import React, { useMemo, useState } from "react";
import { api, Channel, Idea, ProjectDetail } from "./api";
import { channelMode, modeLabel } from "./modes";

const EXAMPLES = [
  "Why Nvidia dominates AI infrastructure",
  "The real reason subscription businesses fail",
  "What actually happens when a model gets cheaper",
  "Why every AI startup is becoming a services company",
  "The hidden cost of moving fast in hardware",
];

export function NewReel({
  channels,
  notify,
  onCreated,
  initialChannel,
}: {
  channels: Channel[];
  notify: (message: string, error?: boolean) => void;
  onCreated: (project: ProjectDetail) => void;
  initialChannel?: string;
}) {
  const [channelSlug, setChannelSlug] = useState(initialChannel ?? channels[0]?.slug ?? "");
  const [idea, setIdea] = useState("");
  const [template, setTemplate] = useState("");
  const [seconds, setSeconds] = useState(channels[0]?.defaults?.target_seconds ?? 24);
  const [heroShotCount, setHeroShotCount] = useState(1);
  const [heroSafe, setHeroSafe] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [ideasBusy, setIdeasBusy] = useState(false);

  const channel = channels.find((c) => c.slug === channelSlug) ?? channels[0];
  const templates = channel?.templates ?? [];
  const activeTemplate = template || templates[0]?.id || "";
  const isLongform = (channel?.content as { mode?: string } | undefined)?.mode === "longform";

  const canStart = useMemo(() => idea.trim().length >= 8 && channel, [idea, channel]);

  const start = async () => {
    if (!channel || !canStart) return;
    setBusy(true);
    try {
      const project = await api.create({
        channel: channel.slug,
        idea: idea.trim(),
        template: activeTemplate,
        options: {
          target_seconds: seconds,
          hero_safe: heroSafe,
          hero_shots: heroShotCount,
        },
      });
      notify("Production queued");
      onCreated(project);
    } catch (error) {
      notify(String(error), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1 className="page-title">{isLongform ? "New documentary" : "New reel"}</h1>
          <p className="page-sub">
            {isLongform
              ? "A chaptered 16:9 documentary: research, cold open, chapters and long-form render."
              : "Start with an idea, not a prompt. The writer handles hook, structure and shot list; you review the story before any expensive rendering happens."}
          </p>
        </div>
      </div>

      <div className="form-grid">
        <div className="stack" style={{ gap: 16 }}>
          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 12 }}>
              1 · Channel
            </div>
            <div className="channel-grid">
              {channels.map((item) => (
                <div
                  key={item.slug}
                  className={`channel-card ${item.slug === channel?.slug ? "selected" : ""}`}
                  onClick={() => {
                    setChannelSlug(item.slug);
                    setTemplate("");
                    setSeconds(item.defaults?.target_seconds ?? ((item.content as { mode?: string } | undefined)?.mode === "longform" ? 1080 : 24));
                  }}
                >
                  <div className="row" style={{ alignItems: "center", gap: 8 }}>
                    <div className="channel-name">
                      <span className="swatch" style={{ background: item.palette?.accent ?? "#888" }} />
                      {item.name}
                    </div>
                    <span className={`pill ${channelMode(item) === "longform" ? "warn" : "neutral"}`}>
                      {modeLabel(channelMode(item))}
                    </span>
                  </div>
                  <div className="channel-desc">
                    {item.positioning || item.niche}
                  </div>
                  <div className="row tiny faint" style={{ marginTop: 8 }}>
                    <span>{item.handle}</span>
                    <span>·</span>
                    <span>{item.templates.length} templates</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card card-pad">
            <div className="row" style={{ marginBottom: 12 }}>
              <div className="card-title">2 · The idea</div>
              <div className="spacer" />
              <button
                className="btn btn-sm"
                disabled={ideasBusy || !channel}
                onClick={async () => {
                  if (!channel) return;
                  setIdeasBusy(true);
                  try {
                    const data = await api.ideas(channel.slug, 6);
                    setIdeas(data.ideas);
                  } catch (error) {
                    notify(String(error), true);
                  } finally {
                    setIdeasBusy(false);
                  }
                }}
              >
                {ideasBusy ? "Thinking…" : "Suggest ideas"}
              </button>
            </div>
            <textarea
              className="idea-box"
              placeholder="A specific claim, question or story. e.g. 'Why Nvidia dominates AI infrastructure'"
              value={idea}
              onChange={(event) => setIdea(event.target.value)}
            />
            {ideas.length > 0 ? (
              <div className="stack" style={{ gap: 8, marginTop: 12 }}>
                {ideas.map((item) => (
                  <div
                    key={item.title}
                    className="template-row"
                    onClick={() => setIdea(item.title)}
                  >
                    <div className="hook-score">{item.score.toFixed(0)}</div>
                    <div>
                      <div className="row" style={{ alignItems: "center", gap: 8 }}>
                      <div className="template-name">{item.title}</div>
                      {item.format ? <span className="pill neutral">{item.format}</span> : null}
                    </div>
                      <div className="template-desc">{item.angle}</div>
                      {item.promise ? (
                        <div className="tiny faint" style={{ marginTop: 4 }}>{item.promise}</div>
                      ) : null}
                      <div className="tiny" style={{ color: "var(--accent)", marginTop: 5 }}>
                        {item.hook}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
            <div className="chips" style={{ marginTop: 12 }}>
              {EXAMPLES.map((example) => (
                <button className="chip" key={example} onClick={() => setIdea(example)}>
                  {example}
                </button>
              ))}
            </div>
            <p className="tiny faint" style={{ marginBottom: 0, marginTop: 12 }}>
              Be specific. "AI is changing everything" gives you a generic reel; a claim with a
              mechanism gives the writer something to argue with.
            </p>
          </div>

          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 12 }}>
              3 · Format
            </div>
            <div className="template-list">
              {templates.map((item) => (
                <div
                  key={item.id}
                  className={`template-row ${item.id === activeTemplate ? "selected" : ""}`}
                  onClick={() => setTemplate(item.id)}
                >
                  <div className="radio" />
                  <div>
                    <div className="template-name">{item.name}</div>
                    <div className="template-desc">{item.description}</div>
                  </div>
                </div>
              ))}
            </div>

            <div className="divider" />
            <div className="row wrap">
              <span className="tiny faint">Target length</span>
              {isLongform
                ? [8, 12, 15, 18, 22, 25].map((minutes) => (
                    <button
                      key={minutes}
                      className="chip"
                      style={seconds === minutes * 60
                        ? { borderColor: "var(--accent)", color: "var(--text)" }
                        : undefined}
                      onClick={() => setSeconds(minutes * 60)}
                    >
                      {minutes}m
                    </button>
                  ))
                : [18, 22, 26, 32].map((value) => (
                    <button
                      key={value}
                      className="chip"
                      style={seconds === value
                        ? { borderColor: "var(--accent)", color: "var(--text)" }
                        : undefined}
                      onClick={() => setSeconds(value)}
                    >
                      {value}s
                    </button>
                  ))}
            </div>

            {!isLongform ? (
              <>
                <div className="divider" />
                <div className="row wrap" style={{ justifyContent: "space-between" }}>
                  <span className="tiny faint">AI hero clips</span>
                  <div className="chips">
                    {[0, 1, 2].map((value) => (
                      <button
                        key={value}
                        className="chip"
                        style={heroShotCount === value
                          ? { borderColor: "var(--accent)", color: "var(--text)" }
                          : undefined}
                        onClick={() => setHeroShotCount(value)}
                      >
                        {value === 0 ? "Off" : `${value} clip${value > 1 ? "s" : ""}`}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="tiny faint" style={{ marginTop: 6, lineHeight: 1.45 }}>
                  One hero clip is recommended. Two doubles motion time; off uses designed
                  camera moves on every still.
                </div>

                <label className="row" style={{ alignItems: "flex-start", gap: 10, cursor: "pointer", marginTop: 14 }}>
                  <input type="checkbox" checked={heroSafe} onChange={(event) => setHeroSafe(event.target.checked)} style={{ marginTop: 2 }} />
                  <span>
                    <span style={{ fontSize: 12.5, fontWeight: 600 }}>Hero-safe shot</span>
                    <span className="tiny faint" style={{ display: "block", marginTop: 3, lineHeight: 1.45 }}>
                      Wide architecture or landscape, no people, hands or faces. Recommended for LTX image-to-video.
                    </span>
                  </span>
                </label>
              </>
            ) : (
              <>
                <div className="divider" />
                <div className="row wrap" style={{ justifyContent: "space-between" }}>
                  <span className="tiny faint">AI motion</span>
                  <div className="chips">
                    {[0, 1, 2].map((value) => (
                      <button
                        key={value}
                        className="chip"
                        style={heroShotCount === value
                          ? { borderColor: "var(--accent)", color: "var(--text)" }
                          : undefined}
                        onClick={() => setHeroShotCount(value)}
                      >
                        {value === 0 ? "Off" : `${value} hero clip${value > 1 ? "s" : ""}`}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="tiny faint" style={{ marginTop: 6, lineHeight: 1.5 }}>
                  One hero clip puts LTX motion on the cold open; the rest of the documentary uses
                  landscape stills with camera movement. Two adds a second hero beat.
                </div>
              </>
            )}
          </div>
        </div>

        <div className="stack" style={{ gap: 14, position: "sticky", top: 74 }}>
          <div className="card card-pad">
            <div className="card-title">Production plan</div>
            <div className="stack" style={{ marginTop: 14, gap: 11 }}>
              {(isLongform
                ? [
                    ["Research", "Sourced claims or a clearly marked unverified brief"],
                    ["Content plan", "Promise, chapters and documentary shot plan"],
                    ["Script", "Cold open, chapters and consequence-led ending"],
                    ["Voice + timing", "Narration drives chapter timing"],
                    ["Keyframes", "One landscape still per chapter, reused with motion"],
                    ["Review A", "You approve the chapters before render"],
                    ["Motion + sound", "Camera moves, score and sound design"],
                    ["Edit", "Documentary composition at 1920×1080"],
                    ["Review B", "Watch the cut, regenerate chapters, export"],
                  ]
                : [
                    ["Research", "Sourced claims, or a clearly marked unverified brief"],
                    ["Content plan", "Promise, hook variants, retention map, shot plan"],
                    ["Script", "Structure, scene narration, loop line"],
                    ["Voice + timing", "Narration drives every duration"],
                    ["Keyframes", "One visual per scene, on-brand"],
                    ["Hook lab", "Top hooks as 3-second test clips"],
                    ["Review A", "You approve the story before spend"],
                    ["Motion + sound", "Camera moves, score, sound design"],
                    ["Edit", "Remotion composition at 1080×1920"],
                    ["Review B", "Watch the cut, regenerate scenes, export"],
                  ]
              ).map(([name, note], index) => (
                <div className="row" key={name} style={{ alignItems: "flex-start" }}>
                  <div className="scene-num">{String(index + 1).padStart(2, "0")}</div>
                  <div>
                    <div style={{ fontSize: 12.5, fontWeight: 600 }}>{name}</div>
                    <div className="tiny faint" style={{ marginTop: 2, lineHeight: 1.45 }}>
                      {note}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card card-pad">
            <div className="row tiny faint">
              <span>Channel</span>
              <b style={{ marginLeft: "auto", color: "var(--text)" }}>{channel?.name ?? "—"}</b>
            </div>
            <div className="row tiny faint" style={{ marginTop: 7 }}>
              <span>Template</span>
              <b style={{ marginLeft: "auto", color: "var(--text)" }}>{activeTemplate}</b>
            </div>
            <div className="row tiny faint" style={{ marginTop: 7 }}>
              <span>Target</span>
              <b style={{ marginLeft: "auto", color: "var(--text)" }}>
                {isLongform ? `${Math.round(seconds / 60)}m · 16:9` : `${seconds}s · 9:16`}
              </b>
            </div>
            <button
              className="btn btn-primary"
              style={{ width: "100%", justifyContent: "center", marginTop: 16 }}
              disabled={!canStart || busy}
              onClick={start}
            >
              {busy ? "Starting…" : "Start production"}
            </button>
            <p className="tiny faint" style={{ marginBottom: 0, marginTop: 10, lineHeight: 1.5 }}>
              You will be asked to approve the script + keyframes, then the final cut.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
