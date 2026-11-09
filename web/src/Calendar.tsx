import React, { useEffect, useMemo, useState } from "react";
import { api, Channel, Idea, ProjectDetail } from "./api";
import { channelMode } from "./modes";

type CalendarIdea = Idea & { date: string };

const WEEKDAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];

function parseDate(value: string) {
  return new Date(`${value}T00:00:00`);
}

function sameDay(a: Date, b: Date) {
  return a.getFullYear() === b.getFullYear()
    && a.getMonth() === b.getMonth()
    && a.getDate() === b.getDate();
}

function dateLabel(value: string) {
  const date = parseDate(value);
  return {
    weekday: WEEKDAYS[(date.getDay() + 6) % 7],
    day: date.getDate(),
    month: date.toLocaleString("en-US", { month: "short" }),
  };
}

function rangeLabel(ideas: CalendarIdea[]) {
  if (!ideas.length) return "No dates planned";
  const first = parseDate(ideas[0].date);
  const last = parseDate(ideas[ideas.length - 1].date);
  const fmt = (date: Date) => date.toLocaleString("en-US", { month: "short", day: "numeric" });
  return `${fmt(first)} – ${fmt(last)}`;
}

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
  const [ideas, setIdeas] = useState<CalendarIdea[]>([]);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState<string | null>(null);
  const [active, setActive] = useState<CalendarIdea | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.channels().then((next) => {
      setChannels(next);
      setChannelSlug((current) => current || next[0]?.slug || "");
    }).catch((error) => notify(String(error), true));
  }, []);

  const load = async (slug = channelSlug, count = days, refresh = false) => {
    if (!slug) return;
    const key = `studio.calendar.${slug}.${count}`;
    if (!refresh) {
      try {
        const cached = JSON.parse(window.localStorage.getItem(key) || "null");
        if (Array.isArray(cached) && cached.length) setIdeas(cached);
      } catch { /* ignore a bad cache */ }
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api.calendar(slug, count, refresh);
      setIdeas(result.ideas);
      window.localStorage.setItem(key, JSON.stringify(result.ideas));
    } catch (err) {
      setError(String(err));
      notify(String(err), true);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (channelSlug) load(channelSlug, days);
  }, [channelSlug]);

  const createDraft = async (item: CalendarIdea) => {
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

  const today = useMemo(() => new Date(), []);
  const weeks = Math.ceil(days / 7);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">Planning</div>
          <h1 className="page-title">Calendar</h1>
          <p className="page-sub">
            Plan the week before rendering anything. Each day carries one format, one
            promise and one hook; create drafts you can review later.
          </p>
        </div>
        <div className="page-actions">
          <span className="pill neutral">{rangeLabel(ideas)}</span>
          <button className="btn" disabled={busy} onClick={() => load(channelSlug, days, true)}>
            {busy ? "Planning…" : "Refresh"}
          </button>
        </div>
      </div>

      <div className="card card-pad calendar-toolbar">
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
                {channel.name}{channelMode(channel) === "longform" ? " · Long" : ""}
              </button>
            ))}
          </div>
          <div className="row wrap">
            <span className="tiny faint">View</span>
            {[7, 14].map((value) => (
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
                {value === 7 ? "Week" : "2 weeks"}
              </button>
            ))}
          </div>
        </div>
      </div>

      {error ? <div className="error-box" style={{ marginBottom: 12 }}>{error}</div> : null}

      {busy && !ideas.length ? (
        <div className="calendar-loading">Generating this period’s plan… usually 10–20 seconds.</div>
      ) : null}
      {busy && !ideas.length ? (
        <div className="calendar-board calendar-skeleton-board">
          {Array.from({ length: days }, (_, index) => (
            <div className="calendar-cell calendar-skeleton" key={`skeleton-${index}`}>
              <div className="skeleton-line" style={{ width: "34%" }} />
              <div className="skeleton-line" style={{ width: "72%", marginTop: 12 }} />
              <div className="skeleton-line" style={{ width: "88%", marginTop: 8 }} />
              <div className="skeleton-line" style={{ width: "60%", marginTop: 8 }} />
            </div>
          ))}
        </div>
      ) : null}

      {ideas.length ? (
        <div className="calendar-board">
          {Array.from({ length: weeks * 7 }, (_, index) => {
            const item = ideas[index];
            if (!item) {
              return <div className="calendar-empty" key={`empty-${index}`} />;
            }
            const date = parseDate(item.date);
            const label = dateLabel(item.date);
            const isToday = sameDay(date, today);
            const isWeekend = [5, 6].includes((date.getDay() + 6) % 7);
            return (
              <div
                className={`calendar-cell ${isToday ? "today" : ""} ${isWeekend ? "weekend" : ""}`}
                key={item.date}
                onMouseEnter={() => setActive(item)}
                onClick={() => setActive(item)}
              >
                <div className="calendar-cell-head">
                  <span className="calendar-weekday">{label.weekday}</span>
                  <span className="calendar-date">{label.day}</span>
                  <span className="calendar-month">{label.month}</span>
                  {isToday ? <span className="calendar-today">TODAY</span> : null}
                </div>
                <div className="calendar-plan">
                  <div className="row" style={{ gap: 6 }}>
                    <span className="pill neutral">{item.format}</span>
                    <span className="tiny faint">{item.score?.toFixed(1)}</span>
                  </div>
                  <h3>{item.title}</h3>
                  <div className="calendar-hook">{item.hook}</div>
                  <button
                    className="btn btn-sm calendar-create"
                    disabled={creating === item.title}
                    onClick={() => createDraft(item)}
                  >
                    {creating === item.title ? "Creating…" : "Create draft"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      ) : null}

      {active ? (
        <div className="calendar-preview card card-pad">
          <div className="row" style={{ alignItems: "flex-start" }}>
            <div>
              <div className="eyebrow">{dateLabel(active.date).weekday} · {dateLabel(active.date).day} {dateLabel(active.date).month}</div>
              <div className="row" style={{ gap: 6 }}>
                <span className="pill neutral">{active.format}</span>
                <span className="tiny faint">Score {active.score?.toFixed(1)}</span>
              </div>
            </div>
            <div className="spacer" />
            <button className="btn btn-sm btn-ghost" onClick={() => setActive(null)}>Close</button>
          </div>
          <h3>{active.title}</h3>
          {active.promise ? <p>{active.promise}</p> : null}
          {active.tension ? <div className="tiny faint">{active.tension}</div> : null}
          <div className="calendar-hook">{active.hook}</div>
          <button
            className="btn btn-primary btn-sm"
            style={{ marginTop: 14 }}
            disabled={creating === active.title}
            onClick={() => createDraft(active)}
          >
            {creating === active.title ? "Creating…" : "Create draft from this day"}
          </button>
        </div>
      ) : null}

      {!ideas.length && !busy ? (
        <div className="card card-pad">
          <div className="card-title">No ideas for this period yet</div>
          <p className="page-sub" style={{ marginBottom: 0 }}>
            Refresh to generate the plan. Ideas use the channel’s format rotation and
            are not rendered until you create a draft.
          </p>
        </div>
      ) : null}
    </div>
  );
}
