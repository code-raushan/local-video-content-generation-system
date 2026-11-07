import React, { useEffect, useState } from "react";
import { api, PerformanceGroup, PerformanceOverview, Project } from "./api";

const pct = (value: number) => `${value.toFixed(1)}%`;
const perK = (value: number) => value.toFixed(1);

const dimensions: { id: keyof PerformanceOverview["learn"]["groups"]; label: string }[] = [
  { id: "format", label: "Format" },
  { id: "hook_type", label: "Hook type" },
  { id: "length", label: "Length" },
  { id: "caption_mode", label: "Caption mode" },
];

function GroupTable({ title, rows }: { title: string; rows: PerformanceGroup[] }) {
  if (!rows.length) return null;
  return (
    <div className="card card-pad">
      <div className="row">
        <div>
          <div className="card-title">{title}</div>
          <div className="card-sub">Median metrics, grouped by the feature on this production.</div>
        </div>
        <div className="spacer" />
        <span className="pill neutral">{rows.length} group{rows.length === 1 ? "" : "s"}</span>
      </div>
      <div className="data-table" style={{ marginTop: 14 }}>
        <div className="data-head perf-head">
          <span>Value</span><span>Posts</span><span>3s view</span><span>Watch</span>
          <span>Shares/1k</span><span>Saves/1k</span>
        </div>
        {rows.map((row) => (
          <div className="data-row perf-row" key={row.value}>
            <span className="mono">{row.value}</span>
            <span>{row.n}</span>
            <span>{pct(row.three_sec_rate)}</span>
            <span>{pct(row.avg_watch_pct)}</span>
            <span>{perK(row.share_rate)}</span>
            <span>{perK(row.save_rate)}</span>
          </div>
        ))}
      </div>
      <div className="tiny faint" style={{ marginTop: 10 }}>
        Small samples are noisy. Treat n &lt; 3 as a hint, not a conclusion.
      </div>
    </div>
  );
}

export function Performance({
  notify,
}: {
  notify: (message: string, error?: boolean) => void;
}) {
  const [data, setData] = useState<PerformanceOverview | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({
    project_id: "", platform: "instagram", posted_at: new Date().toISOString().slice(0, 10),
    views: "", three_sec_views: "", avg_watch_pct: "", shares: "", saves: "", follows: "",
  });

  const load = async (alive = true) => {
    try {
      const [next, recent] = await Promise.all([api.performance(), api.projects()]);
      if (!alive) return;
      setData(next);
      setProjects(recent);
      setForm((current) => ({
        ...current,
        project_id: current.project_id || recent[0]?.id || "",
      }));
    } catch (error) {
      notify(String(error), true);
    } finally {
      if (alive) setLoading(false);
    }
  };

  useEffect(() => {
    let alive = true;
    load(alive);
    return () => {
      alive = false;
    };
  }, []);

  const summary = data?.baseline.summary;
  const rows = data?.rows ?? [];

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">Feedback loop</div>
          <h1 className="page-title">Performance</h1>
          <p className="page-sub">
            Import the numbers that matter, then let the system tell you which formats,
            hooks and lengths are actually travelling.
          </p>
        </div>
        <div className="page-actions">
          <span className={`pill ${data?.baseline.needs_baseline ? "warn" : "good"}`}>
            <span className="dot" />
            {data?.baseline.needs_baseline ? "Baseline needed" : "Baseline ready"}
          </span>
        </div>
      </div>

      {loading ? <div className="card card-pad">Loading performance…</div> : null}

      {!loading && !rows.length ? (
        <div className="card card-pad">
          <div className="card-title">No performance rows yet</div>
          <p className="page-sub" style={{ maxWidth: 760 }}>
            Export the last 10–20 posts from Instagram or YouTube into a CSV. The first
            baseline is what makes the content score meaningful. Use{" "}
            <span className="mono">studio perf import &lt;csv&gt;</span> or add rows from
            the API.
          </p>
          <div className="code-block" style={{ maxWidth: 760 }}>
            <div>project_id,platform,posted_at,views,three_sec_views,avg_watch_pct,likes,comments,shares,saves,follows</div>
            <div>20261107-why-private-credit... ,instagram,2026-11-07,12400,6820,42.1,510,44,180,96,38</div>
          </div>
          <div className="row" style={{ marginTop: 12 }}>
            <span className="tiny faint">Do not scrape. Manual or CSV only.</span>
          </div>
        </div>
      ) : null}

      {summary ? (
        <div className="stats">
          <div className="card stat">
            <div className="stat-label">Posts</div>
            <div className="stat-value">{data?.baseline.posts ?? 0}</div>
            <div className="stat-note">Imported rows</div>
          </div>
          <div className="card stat">
            <div className="stat-label">3s view rate</div>
            <div className="stat-value">{pct(summary.three_sec_rate ?? 0)}</div>
            <div className="stat-note">The first gate</div>
          </div>
          <div className="card stat">
            <div className="stat-label">Avg watch</div>
            <div className="stat-value">{pct(summary.avg_watch_pct ?? 0)}</div>
            <div className="stat-note">Median</div>
          </div>
          <div className="card stat">
            <div className="stat-label">Shares / 1k</div>
            <div className="stat-value">{perK(summary.share_rate ?? 0)}</div>
            <div className="stat-note">Reach signal</div>
          </div>
        </div>
      ) : null}

      {data?.learn.total_posts ? (
        <div className="stack" style={{ gap: 16 }}>
          <div className="section-head" style={{ marginTop: 0 }}>
            <h2>What the numbers say</h2>
            <span className="count">
              {data.learn.total_posts} post{data.learn.total_posts === 1 ? "" : "s"} · median metrics
            </span>
          </div>
          <div className="content-two">
            {dimensions.map((dimension) => (
              <GroupTable
                key={dimension.id}
                title={dimension.label}
                rows={data.learn.groups[dimension.id] ?? []}
              />
            ))}
          </div>
        </div>
      ) : null}

      <details className="card card-pad" style={{ marginTop: 16 }}>
        <summary className="card-title" style={{ cursor: "pointer" }}>
          Add a result manually
        </summary>
        <div className="card-sub" style={{ marginTop: 8 }}>
          Paste the numbers from Instagram or YouTube Insights. Percentages can be entered
          as 42 or 0.42; the API stores 42.0.
        </div>
        <div className="perf-form">
          <label>
            <span>Production</span>
            <select value={form.project_id} onChange={(event) => setForm({ ...form, project_id: event.target.value })}>
              {projects.map((project) => (
                <option key={project.id} value={project.id}>{project.title}</option>
              ))}
            </select>
          </label>
          <label>
            <span>Platform</span>
            <select value={form.platform} onChange={(event) => setForm({ ...form, platform: event.target.value })}>
              <option value="instagram">Instagram</option>
              <option value="youtube">YouTube</option>
              <option value="tiktok">TikTok</option>
            </select>
          </label>
          <label><span>Posted</span><input type="date" value={form.posted_at} onChange={(event) => setForm({ ...form, posted_at: event.target.value })} /></label>
          <label><span>Views</span><input inputMode="numeric" value={form.views} onChange={(event) => setForm({ ...form, views: event.target.value })} /></label>
          <label><span>3s views</span><input inputMode="numeric" value={form.three_sec_views} onChange={(event) => setForm({ ...form, three_sec_views: event.target.value })} /></label>
          <label><span>Avg watch %</span><input inputMode="decimal" value={form.avg_watch_pct} onChange={(event) => setForm({ ...form, avg_watch_pct: event.target.value })} /></label>
          <label><span>Shares</span><input inputMode="numeric" value={form.shares} onChange={(event) => setForm({ ...form, shares: event.target.value })} /></label>
          <label><span>Saves</span><input inputMode="numeric" value={form.saves} onChange={(event) => setForm({ ...form, saves: event.target.value })} /></label>
          <label><span>Follows</span><input inputMode="numeric" value={form.follows} onChange={(event) => setForm({ ...form, follows: event.target.value })} /></label>
        </div>
        <button
          className="btn btn-primary btn-sm"
          style={{ marginTop: 14 }}
          disabled={!form.project_id}
          onClick={async () => {
            try {
              await api.addPerformance({
                project_id: form.project_id,
                platform: form.platform,
                posted_at: form.posted_at,
                views: Number(form.views || 0),
                three_sec_views: Number(form.three_sec_views || 0),
                avg_watch_pct: Number(form.avg_watch_pct || 0),
                shares: Number(form.shares || 0),
                saves: Number(form.saves || 0),
                follows: Number(form.follows || 0),
              });
              notify("Performance saved");
              await load();
            } catch (error) {
              notify(String(error), true);
            }
          }}
        >
          Save result
        </button>
      </details>

      {rows.length ? (
        <div className="card card-pad" style={{ marginTop: 16 }}>
          <div className="card-title">Recent posts</div>
          <div className="card-sub">Latest imported performance, newest first.</div>
          <div className="data-table" style={{ marginTop: 14 }}>
            <div className="data-head perf-post-head">
              <span>Date</span><span>Title</span><span>Platform</span><span>Views</span>
              <span>3s</span><span>Watch</span><span>Shares/1k</span>
            </div>
            {rows.slice(0, 30).map((row) => (
              <div className="data-row perf-post-row" key={row.id}>
                <span className="mono">{(row.posted_at || "").slice(0, 10)}</span>
                <span>{(row.title || row.project_id).slice(0, 46)}</span>
                <span>{row.platform}</span>
                <span>{row.views.toLocaleString()}</span>
                <span>{pct(row.three_sec_rate)}</span>
                <span>{pct(row.avg_watch_pct)}</span>
                <span>{perK(row.share_rate)}</span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
