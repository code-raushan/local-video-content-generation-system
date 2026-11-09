import React, { useEffect, useRef, useState } from "react";
import {
  api,
  duration,
  fileUrl,
  Job,
  ProjectDetail,
  QCItem,
  Scene,
  STATUS_LABEL,
  STATUS_TONE,
  StudioEvent,
  wait,
} from "./api";

export type Route =
  | { name: "dashboard" }
  | { name: "new"; channel?: string }
  | { name: "review" }
  | { name: "queue" }
  | { name: "settings" }
  | { name: "performance" }
  | { name: "calendar" }
  | { name: "new-channel" }
  | { name: "project"; id: string }
  | { name: "channel"; slug: string };

function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (parts[0] === "new") return { name: "new", channel: parts[1] };
  if (parts[0] === "review") return { name: "review" };
  if (parts[0] === "queue") return { name: "queue" };
  if (parts[0] === "settings") return { name: "settings" };
  if (parts[0] === "performance") return { name: "performance" };
  if (parts[0] === "calendar") return { name: "calendar" };
  if (parts[0] === "new-channel") return { name: "new-channel" };
  if (parts[0] === "p" && parts[1]) return { name: "project", id: parts[1] };
  if (parts[0] === "c" && parts[1]) return { name: "channel", slug: parts[1] };
  return { name: "dashboard" };
}

export function useRoute(): [Route, (route: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = (next: Route) => {
    const hash =
      next.name === "project"
        ? `#/p/${next.id}`
        : next.name === "channel"
          ? `#/c/${next.slug}`
          : next.name === "new" && next.channel
            ? `#/new/${next.channel}`
            : `#/${next.name === "dashboard" ? "" : next.name}`;
    if (window.location.hash === hash) setRoute(next);
    else window.location.hash = hash;
  };
  return [route, navigate];
}

export function Toast({ message, error }: { message: string; error?: boolean }) {
  return <div className={`toast ${error ? "error" : ""}`}>{message}</div>;
}

export function StatusPill({ status }: { status: string }) {
  const tone = STATUS_TONE[status] ?? "neutral";
  return (
    <span className={`pill ${tone}`}>
      <span className="dot" />
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}

function stageSeconds(job: Job, now: number): number | null {
  if (!job.started_at) return null;
  const start = new Date(job.started_at).getTime();
  if (Number.isNaN(start)) return null;
  const end = job.ended_at ? new Date(job.ended_at).getTime() : now;
  if (Number.isNaN(end) || end < start) return null;
  return (end - start) / 1000;
}

export function StageRail({ detail }: { detail: ProjectDetail }) {
  const jobs = [...detail.jobs].sort((a, b) => a.seq - b.seq);
  const [now, setNow] = useState(Date.now());
  const running = jobs.some((job) => job.status === "running");
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [running]);
  return (
    <div className="stage-rail">
      {jobs.map((job, index) => {
        const state =
          job.status === "done"
            ? "done"
            : job.status === "running"
              ? "running"
              : job.status === "waiting"
                ? "waiting"
                : job.status === "failed" || job.status === "rejected"
                  ? "failed"
                  : "pending";
        return (
          <div className={`stage-node ${state}`} key={job.stage}>
            {index < jobs.length - 1 && <div className="connector" />}
            <div className="bullet">
              {state === "done" ? "✓" : state === "running" ? "•" : index + 1}
            </div>
            <div className="stage-name">{jobLabel(job)}</div>
            <div className="stage-time">
              {stageSeconds(job, now) !== null ? duration(stageSeconds(job, now) ?? undefined) : "—"}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function jobLabel(job: Job) {
  const labels: Record<string, string> = {
    research: "Research",
    script: "Script",
    voice: "Voice",
    align: "Timing",
    storyboard: "Storyboard",
    stills: "Keyframes",
    gate_a: "Review A",
    motion: "Motion",
    music: "Music",
    sfx: "Sound",
    assemble: "Edit",
    qc: "QC",
    review: "AI review",
    gate_b: "Review B",
    master: "Master",
  };
  return labels[job.stage] ?? job.stage;
}

export function ProgressStrip({ detail }: { detail: ProjectDetail }) {
  const jobs = detail.jobs ?? [];
  const done = jobs.filter((j) => j.status === "done").length;
  const current = jobs.find((j) => j.status === "running");
  const pct = Math.round((done / Math.max(1, jobs.length)) * 100);
  return (
    <div className="card progress-strip">
      {current ? <div className="spinner" /> : null}
      <div className="grow">
        <div className="row" style={{ marginBottom: 7 }}>
          <span style={{ fontSize: 12.5, fontWeight: 600 }}>
            {current ? jobLabel(current) : STATUS_LABEL[detail.status] ?? detail.status}
          </span>
          <span className="faint tiny" style={{ marginLeft: "auto" }}>
            {current?.message || `${done} of ${jobs.length} stages`}
          </span>
        </div>
        <div className="bar">
          <span style={{ width: `${current ? Math.max(pct, 4) : pct}%` }} />
        </div>
      </div>
      <div className="pct">{pct}%</div>
    </div>
  );
}

export function SceneRow({
  scene,
  index,
  actions,
}: {
  scene: Scene;
  index: number;
  actions?: React.ReactNode;
}) {
  return (
    <div className="scene-row">
      <div className="scene-num">{String(index + 1).padStart(2, "0")}</div>
      <div className="grow">
        <div className="scene-cap">{scene.caption}</div>
        <div className="scene-text">{scene.narration}</div>
        <div className="row tiny faint" style={{ marginTop: 6 }}>
          <span>{scene.beat || "beat"}</span>
          <span>·</span>
          <span>{scene.visual_type === "ai_video" ? "AI video" : "still + camera"}</span>
          {scene.image_prompt ? (
            <>
              <span>·</span>
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {scene.image_prompt}
              </span>
            </>
          ) : null}
        </div>
      </div>
      <div className="scene-dur">{duration(scene.duration)}</div>
      {actions}
    </div>
  );
}

export function Keyframes({
  detail,
  onRegenerate,
}: {
  detail: ProjectDetail;
  onRegenerate?: (sceneId: string) => void;
}) {
  const scenes = detail.storyboard?.scenes ?? [];
  if (!scenes.length) return <div className="empty">No keyframes yet.</div>;
  return (
    <div className="keyframe-grid">
      {scenes.map((scene) => {
        const src = scene.thumb || scene.image;
        return (
          <div className="keyframe" key={scene.id}>
            {src ? <img src={fileUrl(src)} alt={scene.caption} /> : <div style={{ aspectRatio: "9/16" }} />}
            <div className="kf-label">{scene.caption}</div>
            {onRegenerate ? (
              <button
                className="btn btn-sm"
                style={{ position: "absolute", top: 8, right: 8, padding: "4px 8px" }}
                onClick={() => onRegenerate(scene.id)}
              >
                ↻
              </button>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

export function QcList({ items }: { items: QCItem[] }) {
  if (!items?.length) return <div className="empty">No QC report yet.</div>;
  return (
    <div>
      {items.map((item) => (
        <div className="qc-item" key={item.id}>
          <div className={`qc-icon ${item.status}`}>
            {item.status === "pass" ? "✓" : item.status === "warn" ? "!" : "×"}
          </div>
          <div className="qc-label">{item.label}</div>
          <div className="qc-value">{item.value ?? item.detail ?? ""}</div>
        </div>
      ))}
    </div>
  );
}

export function LogPanel({ projectId, refreshKey }: { projectId: string; refreshKey?: string }) {
  const [events, setEvents] = useState<StudioEvent[]>([]);
  const [last, setLast] = useState(0);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setEvents([]);
    setLast(0);
  }, [projectId]);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const data = await api.events(projectId, last);
        if (!alive) return;
        if (data.events.length) {
          setEvents((prev) => [...prev, ...data.events].slice(-400));
          setLast(data.last);
        }
      } catch {
        /* ignore */
      }
    };
    tick();
    const timer = window.setInterval(tick, 2000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [projectId, last, refreshKey]);

  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [events]);

  return (
    <div className="log" ref={box}>
      {events.length === 0 && <div className="faint">Waiting for events…</div>}
      {events.map((event) => (
        <div className={`log-line ${event.level}`} key={event.id}>
          <span className="t">{event.ts?.slice(11, 19)}</span>
          <span className="s">{event.stage ?? "studio"}</span>
          <span>{event.message}</span>
        </div>
      ))}
    </div>
  );
}

export function useDetail(id: string) {
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const data = await api.project(id);
        if (!alive) return;
        setDetail(data);
        setError(null);
      } catch (err) {
        if (alive) setError(String(err));
      }
    };
    tick();
    const timer = window.setInterval(tick, 1500);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [id]);

  return { detail, error, refresh: async () => setDetail(await api.project(id)) };
}

export { wait };
