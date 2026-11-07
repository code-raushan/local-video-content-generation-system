import React, { useEffect, useState } from "react";
import { api, Channel, Idea, ProjectDetail } from "./api";

export function Calendar({
  notify,
  onCreated,
}: {
  notify: (message: string, error?: boolean) => void;
  onCreated: (project: ProjectDetail) => void;
}) {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [channelSlug, setChannelSlug] = useState("");
  const [days, setDays] = useState(7);
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState<string | null>(null);

  useEffect(() => {
    api.channels().then((next) => {
      setChannels(next);
      setChannelSlug((current) => current || next[0]?.slug || "");
    }).catch((error) => notify(String(error), true));
  }, []);

  const load = async (slug = channelSlug, count = days) => {
    if (!slug) return;
    setBusy(true);
    try {
      const result = await api.calendar(slug, count);
      setIdeas(result.ideas);
    } catch (error) {
      notify(String(error), true);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (channelSlug) load(channelSlug, days);
  }, [channelSlug]);

  const createDraft = async (item: Idea) => {
    const channel = channels.find((entry) => entry.slug === channelSlug);
    setCreating(item.title);
    try {
      const project = await api.create({
        channel: channelSlug,
        idea: item.title,
        template: item.format || undefined,
        options: { target_seconds: channel?.defaults?.target_seconds ?? 24 },
        start: false,
      });
      notify("Draft created — review it in the studio");
      onCreated(project);
    } catch (error) {
      notify(String(error), true);
    } finally {
      setCreating(null);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">Planning</div>
          <h1 className="page-title">Calendar</h1>
          <p className="page-sub">
            Plan the week before rendering anything. Each idea arrives with a format, a
            promise and a hook; create drafts you can review later.
          </p>
        </div>
        <div className="page-actions">
          <button className="btn" disabled={busy} onClick={() => load()}>
            {busy ? "Planning…" : "Refresh week"}
          </button>
        </div>
      </div>

      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="row wrap" style={{ justifyContent: "space-between" }}>
          <div className="row wrap">
            <span className="tiny faint">Channel</span>
            {channels.map((channel) => (
              <button
                key={channel.slug}
                className="chip"
                style={channelSlug === channel.slug
                  ? { borderColor: "var(--accent)", color: "var(--text)" }
                  : undefined}
                onClick={() => setChannelSlug(channel.slug)}
              >
                {channel.name}
              </button>
            ))}
          </div>
          <div className="row wrap">
            <span className="tiny faint">Days</span>
            {[3, 7, 14].map((value) => (
              <button
                key={value}
                className="chip"
                style={days === value
                  ? { borderColor: "var(--accent)", color: "var(--text)" }
                  : undefined}
                onClick={() => {
                  setDays(value);
                  load(channelSlug, value);
                }}
              >
                {value}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="calendar-grid">
        {ideas.map((item, index) => (
          <div className="card card-pad calendar-card" key={`${item.title}-${index}`}>
            <div className="row">
              <span className="calendar-day">DAY {String(index + 1).padStart(2, "0")}</span>
              <span className="pill neutral">{item.format || "format"}</span>
            </div>
            <h3>{item.title}</h3>
            {item.promise ? <p className="page-sub">{item.promise}</p> : null}
            {item.tension ? <div className="tiny faint">{item.tension}</div> : null}
            <div className="calendar-hook">{item.hook}</div>
            <div className="row" style={{ marginTop: 14 }}>
              <span className="tiny faint">Score {item.score?.toFixed(1) ?? "—"}</span>
              <div className="spacer" />
              <button
                className="btn btn-sm"
                disabled={creating === item.title}
                onClick={() => createDraft(item)}
              >
                {creating === item.title ? "Creating…" : "Create draft"}
              </button>
            </div>
          </div>
        ))}
      </div>

      {!ideas.length && !busy ? (
        <div className="card card-pad">
          <div className="card-title">No ideas for this week yet</div>
          <p className="page-sub" style={{ marginBottom: 0 }}>
            Refresh the week to generate a plan. Ideas use the channel’s format rotation
            and are not rendered until you create a draft.
          </p>
        </div>
      ) : null}
    </div>
  );
}
