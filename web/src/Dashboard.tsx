import React, { useEffect, useMemo, useState } from "react";
import { Channel, Health, Project, fileUrl, timeAgo } from "./api";
import { Route, StatusPill } from "./components";
import { modeLabel, modeShort, projectMode } from "./modes";

export function Dashboard({
  projects,
  channels,
  navigate,
  health,
  title,
  subtitle,
  channelSlug,
}: {
  projects: Project[];
  channels: Channel[];
  navigate: (route: Route) => void;
  health: Health | null;
  title?: string;
  subtitle?: string;
  channelSlug?: string;
}) {
  const [filter, setFilter] = useState<string>(channelSlug ?? "all");
  const [modeFilter, setModeFilter] = useState<"all" | "shorts" | "longform">("all");
  const newRoute: Route = channelSlug ? { name: "new", channel: channelSlug } : { name: "new" };

  useEffect(() => {
    if (channelSlug) setFilter(channelSlug);
  }, [channelSlug]);

  const filtered = useMemo(
    () => projects.filter((p) =>
      (filter === "all" || p.channel === filter)
      && (modeFilter === "all" || projectMode(p, channels) === modeFilter),
    ),
    [projects, filter, modeFilter, channels],
  );

  const active = projects.filter((p) => ["queued", "running"].includes(p.status)).length;
  const review = projects.filter((p) => p.status.startsWith("awaiting_gate")).length;
  const ready = projects.filter((p) => p.status === "done").length;
  const failed = projects.filter((p) => p.status === "failed").length;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1 className="page-title">{title ?? "Studio"}</h1>
          <p className="page-sub">
            {subtitle ??
              "One idea in, one finished video out — Reels/Shorts or long-form. Two review gates, everything else runs locally."}
          </p>
        </div>
        <div className="page-actions">
          <button className="btn btn-primary" onClick={() => navigate(newRoute)}>
            New video
          </button>
        </div>
      </div>

      {!title && (
        <div className="stats">
          <div className="card stat">
            <div className="stat-label">In production</div>
            <div className="stat-value">{active}</div>
            <div className="stat-note">{health?.runner?.queued ?? 0} queued</div>
          </div>
          <div className="card stat">
            <div className="stat-label">Needs review</div>
            <div className="stat-value">{review}</div>
            <div className="stat-note">script or final cut</div>
          </div>
          <div className="card stat">
            <div className="stat-label">Ready</div>
            <div className="stat-value">{ready}</div>
            <div className="stat-note">exported masters</div>
          </div>
          <div className="card stat">
            <div className="stat-label">Runner</div>
            <div className="stat-value" style={{ fontSize: 18, marginTop: 12 }}>
              {health?.runner?.paused ? "Paused" : health?.runner?.current ? "Working" : "Idle"}
            </div>
            <div className="stat-note">
              {health ? `${health.system.available_ram_gb.toFixed(0)} GB RAM free` : "—"}
            </div>
          </div>
        </div>
      )}

      <div className="section-head">
        <h2>{title ?? "Productions"}</h2>
        <span className="count">{filtered.length}</span>
        <div className="chips" style={{ marginLeft: "auto" }}>
          {(["all", "shorts", "longform"] as const).map((mode) => (
            <button
              key={mode}
              className="chip"
              style={modeFilter === mode ? { borderColor: "var(--accent)", color: "var(--text)" } : undefined}
              onClick={() => setModeFilter(mode)}
            >
              {mode === "all" ? "All formats" : modeLabel(mode)}
            </button>
          ))}
          <span className="chip-divider" />
          <button
            className="chip"
            style={filter === "all" ? { borderColor: "var(--accent)", color: "var(--text)" } : undefined}
            onClick={() => setFilter("all")}
          >
            All
          </button>
          {channels.map((channel) => (
            <button
              key={channel.slug}
              className="chip"
              style={
                filter === channel.slug
                  ? { borderColor: "var(--accent)", color: "var(--text)" }
                  : undefined
              }
              onClick={() => setFilter(channel.slug)}
            >
              {channel.name}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="empty">
          Nothing here yet. <br />
          <button
            className="btn btn-sm"
            style={{ marginTop: 14 }}
            onClick={() => navigate(newRoute)}
          >
            Start the first video
          </button>
        </div>
      ) : (
        <div className="project-grid">
          {filtered.map((project) => {
            const channel = channels.find((c) => c.slug === project.channel);
            return (
              <div
                className="card project-card"
                key={project.id}
                onClick={() => navigate({ name: "project", id: project.id })}
              >
                <div className="project-thumb">
                  {project.cover ? (
                    <img src={fileUrl(project.cover)} alt="" />
                  ) : project.thumb ? (
                    <img src={fileUrl(project.thumb)} alt="" />
                  ) : (
                    <div
                      style={{
                        width: "100%",
                        height: "100%",
                        background: `linear-gradient(160deg, ${
                          channel?.palette?.panel ?? "#12151a"
                        }, ${channel?.palette?.bg ?? "#08090b"})`,
                      }}
                    />
                  )}
                  <div className="overlay" />
                  <div className="thumb-top">
                    <StatusPill status={project.status} />
                    <span className={`pill ${projectMode(project, channels) === "longform" ? "warn" : "neutral"}`}>
                      {modeShort(projectMode(project, channels))}
                    </span>
                  </div>
                  <div className="thumb-bottom">
                    <div className="row tiny" style={{ color: "rgba(237,235,229,.72)" }}>
                      <span
                        className="swatch"
                        style={{ background: channel?.palette?.accent ?? "#ff4d2e" }}
                      />
                      {channel?.name ?? project.channel}
                      <span style={{ marginLeft: "auto" }}>{timeAgo(project.updated_at)}</span>
                    </div>
                  </div>
                </div>
                <div className="project-body">
                  <div className="project-name">{project.title}</div>
                  <div className="project-meta">
                    <span className="mono">{project.template}</span>
                    <span>·</span>
                    <span>{modeShort(projectMode(project, channels))}</span>
                    <span>·</span>
                    <span>{project.stage ?? project.status}</span>
                  </div>
                </div>
              </div>
            );
          })}
          <div className="new-card" onClick={() => navigate(newRoute)}>
            <div className="new-plus">+</div>
            <div style={{ fontWeight: 600 }}>New video</div>
            <div className="tiny faint">Reels/Shorts or long-form</div>
          </div>
        </div>
      )}
      {failed > 0 && (
        <p className="tiny faint" style={{ marginTop: 18 }}>
          {failed} production{failed > 1 ? "s" : ""} stopped with an error. Open one to see the log.
        </p>
      )}
    </div>
  );
}
