import React, { useEffect, useState } from "react";
import { api, Health, Project, Channel } from "./api";
import { Dashboard } from "./Dashboard";
import { NewReel } from "./NewReel";
import { ProjectView } from "./ProjectView";
import { Settings } from "./Settings";
import { Performance } from "./Performance";
import { Calendar } from "./Calendar";
import { NewChannel } from "./NewChannel";
import { channelMode, modeLabel } from "./modes";
import { Toast, useRoute } from "./components";

export function App() {
  const [route, navigate] = useRoute();
  const [health, setHealth] = useState<Health | null>(null);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [toast, setToast] = useState<{ message: string; error?: boolean } | null>(null);

  const notify = (message: string, error = false) => {
    setToast({ message, error });
    window.setTimeout(() => setToast(null), 4200);
  };

  const refresh = async () => {
    try {
      const [h, c, p] = await Promise.all([api.health(), api.channels(), api.projects()]);
      setHealth(h);
      setChannels(c);
      setProjects(p);
    } catch {
      /* the API may still be starting */
    }
  };

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 4000);
    return () => window.clearInterval(timer);
  }, []);

  const active = projects.filter((p) =>
    ["queued", "running", "awaiting_gate_a", "awaiting_gate_b"].includes(p.status),
  );
  const review = projects.filter((p) => p.status.startsWith("awaiting_gate"));

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand" onClick={() => navigate({ name: "dashboard" })} style={{ cursor: "pointer" }}>
          <div className="brand-mark" />
          <div>
            <div className="brand-name">Studio</div>
            <div className="brand-sub">local reels</div>
          </div>
        </div>

        <nav className="nav">
          <div
            className={`nav-item ${route.name === "dashboard" ? "active" : ""}`}
            onClick={() => navigate({ name: "dashboard" })}
          >
            <span className="nav-dot" /> Studio
          </div>
          <div
            className={`nav-item ${route.name === "new" ? "active" : ""}`}
            onClick={() => navigate({ name: "new" })}
          >
            <span className="nav-dot" /> New video
          </div>
          <div
            className={`nav-item ${route.name === "review" ? "active" : ""}`}
            onClick={() => navigate({ name: "review" })}
          >
            <span className="nav-dot" /> Needs review
            {review.length > 0 && <span className="nav-count">{review.length}</span>}
          </div>
          <div
            className={`nav-item ${route.name === "queue" ? "active" : ""}`}
            onClick={() => navigate({ name: "queue" })}
          >
            <span className="nav-dot" /> Queue
            {active.length > 0 && <span className="nav-count">{active.length}</span>}
          </div>
          <div
            className={`nav-item ${route.name === "calendar" ? "active" : ""}`}
            onClick={() => navigate({ name: "calendar" })}
          >
            <span className="nav-dot" /> Calendar
          </div>
          <div
            className={`nav-item ${route.name === "performance" ? "active" : ""}`}
            onClick={() => navigate({ name: "performance" })}
          >
            <span className="nav-dot" /> Performance
          </div>
          <div
            className={`nav-item ${route.name === "settings" ? "active" : ""}`}
            onClick={() => navigate({ name: "settings" })}
          >
            <span className="nav-dot" /> Settings
          </div>

          {(["shorts", "longform"] as const).map((mode) => {
            const group = channels.filter((channel) => channelMode(channel) === mode);
            if (!group.length) return null;
            return (
              <React.Fragment key={mode}>
                <div className="nav-label">{mode === "longform" ? "Long-form channels" : "Reels / Shorts channels"}</div>
                {group.map((channel) => (
                  <div
                    key={channel.slug}
                    className={`nav-item ${route.name === "channel" && route.slug === channel.slug ? "active" : ""}`}
                    onClick={() => navigate({ name: "channel", slug: channel.slug })}
                  >
                    <span className="swatch" style={{ background: channel.palette?.accent ?? "#888" }} />
                    {channel.name}
                  </div>
                ))}
              </React.Fragment>
            );
          })}
          <div
            className={`nav-item ${route.name === "new-channel" ? "active" : ""}`}
            onClick={() => navigate({ name: "new-channel" })}
          >
            <span className="nav-dot" /> + New channel
          </div>
        </nav>

        <div className="sidebar-foot">
          <div className="sys-row">
            <span>Runner</span>
            <b>{health?.runner?.current ? "busy" : health?.runner?.paused ? "paused" : "idle"}</b>
          </div>
          <div className="sys-row">
            <span>Queue</span>
            <b>{health?.runner?.queued ?? 0}</b>
          </div>
          <div className="sys-row">
            <span>RAM free</span>
            <b>{health ? `${health.system.available_ram_gb.toFixed(0)} GB` : "—"}</b>
          </div>
          <div className="sys-row">
            <span>Disk</span>
            <b>{health ? `${health.system.free_gb.toFixed(0)} GB` : "—"}</b>
          </div>
          <div className="sys-row">
            <span>Renderer</span>
            <b>{health?.system.remotion ? "ready" : "missing"}</b>
          </div>
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <div className="crumbs">
            <span>Studio</span>
            <span>/</span>
            <b>
              {route.name === "dashboard"
                ? "Overview"
                : route.name === "new"
                  ? "New video"
                  : route.name === "project"
                    ? "Production"
                    : route.name === "review"
                      ? "Needs review"
                      : route.name === "queue"
                        ? "Queue"
                        : route.name === "settings"
                          ? "Settings"
                          : route.name === "performance"
                            ? "Performance"
                            : route.name === "calendar"
                              ? "Calendar"
                              : route.name === "new-channel"
                                ? "New channel"
                          : route.name === "channel"
                          ? route.slug
                          : ""}
            </b>
          </div>
          <div className="top-actions">
            {health?.runner?.paused ? (
              <button
                className="btn btn-sm"
                onClick={async () => {
                  await api.unpause();
                  notify("Runner resumed");
                  refresh();
                }}
              >
                Resume runner
              </button>
            ) : (
              <button
                className="btn btn-sm btn-ghost"
                onClick={async () => {
                  await api.pause();
                  notify("Runner paused after the current job");
                  refresh();
                }}
              >
                Pause
              </button>
            )}
            <button className="btn btn-sm btn-primary" onClick={() => navigate({ name: "new" })}>
              New video
            </button>
          </div>
        </div>

        {route.name === "dashboard" && (
          <Dashboard projects={projects} channels={channels} navigate={navigate} health={health} />
        )}
        {route.name === "new" && (
          <NewReel
            channels={channels}
            notify={notify}
            initialChannel={route.channel}
            onCreated={(project) => navigate({ name: "project", id: project.id })}
          />
        )}
        {route.name === "project" && (
          <ProjectView id={route.id} notify={notify} navigate={navigate} />
        )}
        {route.name === "settings" && <Settings notify={notify} />}
        {route.name === "performance" && <Performance notify={notify} />}
        {route.name === "calendar" && (
          <Calendar
            notify={notify}
            onCreated={(project) => navigate({ name: "project", id: project.id })}
          />
        )}
        {route.name === "new-channel" && (
          <NewChannel
            channels={channels}
            notify={notify}
            onCreated={(channel) => {
              setChannels((current) => [...current, channel]);
              navigate({ name: "channel", slug: channel.slug });
            }}
          />
        )}
        {(route.name === "review" || route.name === "queue") && (
          <Dashboard
            projects={route.name === "review" ? review : active}
            channels={channels}
            navigate={navigate}
            health={health}
            title={route.name === "review" ? "Needs your review" : "In production"}
            subtitle={
              route.name === "review"
                ? "Two cheap gates. Approve the story, then approve the cut."
                : "Work currently running or waiting in the local queue."
            }
          />
        )}
        {route.name === "channel" && (
          <Dashboard
            projects={projects.filter((p) => p.channel === route.slug)}
            channels={channels}
            navigate={navigate}
            health={health}
            channelSlug={route.slug}
            title={channels.find((c) => c.slug === route.slug)?.name ?? route.slug}
            subtitle={
              (() => {
                const channel = channels.find((c) => c.slug === route.slug);
                return channel
                  ? `${modeLabel(channelMode(channel))} · ${channel.positioning ?? channel.niche}`
                  : "Channel productions";
              })()
            }
          />
        )}
      </main>

      <nav className="mobile-nav">
        <button
          className={route.name === "dashboard" ? "active" : ""}
          onClick={() => navigate({ name: "dashboard" })}
        >
          Studio
        </button>
        <button className={route.name === "new" ? "active" : ""} onClick={() => navigate({ name: "new" })}>
          New
        </button>
        <button className={route.name === "review" ? "active" : ""} onClick={() => navigate({ name: "review" })}>
          Review{review.length ? ` (${review.length})` : ""}
        </button>
        <button className={route.name === "queue" ? "active" : ""} onClick={() => navigate({ name: "queue" })}>
          Queue
        </button>
        <button className={route.name === "performance" ? "active" : ""} onClick={() => navigate({ name: "performance" })}>
          Metrics
        </button>
        <button className={route.name === "settings" ? "active" : ""} onClick={() => navigate({ name: "settings" })}>
          Settings
        </button>
      </nav>

      {toast && <Toast message={toast.message} error={toast.error} />}
    </div>
  );
}
