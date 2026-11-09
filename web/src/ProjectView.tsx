import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  duration as fmtDuration,
  downloadUrl,
  fileUrl,
  ProjectDetail,
  STATUS_LABEL,
  timeAgo,
} from "./api";
import { ContentPlanPanel } from "./ContentPlanPanel";
import {
  Keyframes,
  LogPanel,
  ProgressStrip,
  QcList,
  Route,
  SceneRow,
  StageRail,
  StatusPill,
  useDetail,
} from "./components";

type Tab =
  | "activity"
  | "content"
  | "storyboard"
  | "script"
  | "keyframes"
  | "brief"
  | "cut"
  | "quality"
  | "review"
  | "scenes"
  | "delivery";

function defaultTab(status: string): Tab {
  if (status === "awaiting_gate_a") return "storyboard";
  if (status === "awaiting_gate_b") return "cut";
  if (status === "done") return "delivery";
  return "activity";
}

export function ProjectView({
  id,
  notify,
  navigate,
}: {
  id: string;
  notify: (message: string, error?: boolean) => void;
  navigate: (route: Route) => void;
}) {
  const { detail, error, refresh } = useDetail(id);
  const [tab, setTab] = useState<Tab>("activity");
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  const [sceneTarget, setSceneTarget] = useState<string | null>(null);
  const [hookBusy, setHookBusy] = useState(false);
  const [sceneNote, setSceneNote] = useState("");
  const [captionText, setCaptionText] = useState("");
  const lastStatus = useRef("");

  useEffect(() => {
    if (detail && detail.status !== lastStatus.current) {
      lastStatus.current = detail.status;
      setTab(defaultTab(detail.status));
      setFeedback("");
    }
  }, [detail?.status]);

  const gate = detail?.status === "awaiting_gate_a" ? "a" : detail?.status === "awaiting_gate_b" ? "b" : null;
  const preview = useMemo(
    () => detail?.artifacts.find((a) => a.kind === "preview")?.path ?? null,
    [detail],
  );
  const final = useMemo(
    () => detail?.artifacts.find((a) => a.kind === "final")?.path ?? null,
    [detail],
  );
  const cover = useMemo(
    () => detail?.artifacts.find((a) => a.kind === "cover")?.path ?? null,
    [detail],
  );
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const productionSeconds = useMemo(() => {
    let total = 0;
    for (const job of detail?.jobs ?? []) {
      if (!job.started_at) continue;
      const start = new Date(job.started_at).getTime();
      const end = job.ended_at ? new Date(job.ended_at).getTime() : now;
      if (!Number.isNaN(start) && !Number.isNaN(end) && end >= start) {
        total += (end - start) / 1000;
      }
    }
    return total;
  }, [detail?.jobs, now]);

  useEffect(() => {
    if (tab !== "delivery" || !detail) return;
    const path = detail.artifacts.find((a) => a.kind === "caption")?.path;
    if (!path) return;
    fetch(fileUrl(path))
      .then((r) => r.text())
      .then(setCaptionText)
      .catch(() => setCaptionText(""));
  }, [tab, detail?.id]);

  if (!detail) {
    return (
      <div className="page">
        <div className="skeleton" style={{ height: 34, width: 420, marginBottom: 18 }} />
        <div className="skeleton" style={{ height: 90, marginBottom: 18 }} />
        <div className="skeleton" style={{ height: 420 }} />
        {error && <div className="error-box" style={{ marginTop: 16 }}>{error}</div>}
      </div>
    );
  }

  const script = detail.script ?? detail.latest_version?.script ?? null;
  const storyboard = detail.storyboard ?? detail.latest_version?.storyboard ?? null;
  const qc = detail.qc;
  const channelSlug = detail.channel;

  const approve = async (decision: "approved" | "rejected") => {
    if (!gate) return;
    setBusy(true);
    try {
      await api.approve(detail.id, gate, decision, feedback);
      if (decision === "rejected") {
        await api.revise(detail.id, gate === "a" ? "script" : "edit", feedback);
        notify("Changes requested — regenerating");
      } else {
        notify(gate === "a" ? "Approved — producing the cut" : "Approved — exporting master");
      }
      setFeedback("");
    } catch (err) {
      notify(String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const regenerateScene = async () => {
    if (!sceneTarget) return;
    setBusy(true);
    try {
      await api.revise(detail.id, `scene:${sceneTarget}`, sceneNote);
      notify(`Regenerating ${sceneTarget}`);
      setSceneTarget(null);
      setSceneNote("");
    } catch (err) {
      notify(String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const tabs: { id: Tab; label: string }[] = [
    { id: "activity", label: "Live" },
    { id: "content", label: "Content" },
    { id: "storyboard", label: "Storyboard" },
    { id: "script", label: "Script" },
    { id: "keyframes", label: "Keyframes" },
    { id: "brief", label: "Research" },
    { id: "cut", label: "Cut" },
    { id: "quality", label: "Quality" },
    { id: "review", label: "AI review" },
    { id: "scenes", label: "Scenes" },
    { id: "delivery", label: "Delivery" },
  ];

  return (
    <div className="page" style={{ paddingBottom: gate ? 150 : 90 }}>
      <div className="project-head">
        <div className="grow">
          <div className="row">
            <button className="btn btn-sm btn-ghost" onClick={() => navigate({ name: "dashboard" })}>
              ← Studio
            </button>
            <StatusPill status={detail.status} />
            <span className="pill neutral">{channelSlug}</span>
            <span className="pill neutral">{detail.template}</span>
            <span className={`pill ${detail.mode === "longform" ? "warn" : "neutral"}`}>
              {detail.mode === "longform" ? "Long-form 16:9" : "Reels / Shorts 9:16"}
            </span>
          </div>
          <h1>{detail.title}</h1>
          <div className="project-idea">{detail.idea}</div>
        </div>
        <div className="row">
          {final ? (
            <a
              className="btn btn-primary"
              href={downloadUrl(detail.id)}
              download={`${detail.id}.mp4`}
            >
              Download master
            </a>
          ) : null}
          {detail.status === "failed" ? (
            <button
              className="btn"
              onClick={async () => {
                await api.resume(detail.id);
                notify("Resuming");
              }}
            >
              Retry
            </button>
          ) : null}
          <button
            className="btn btn-sm btn-ghost"
            onClick={async () => {
              if (!window.confirm("Delete this production and its files?")) return;
              await api.deleteProject(detail.id);
              navigate({ name: "dashboard" });
            }}
          >
            Delete
          </button>
        </div>
      </div>

      {detail.error ? <div className="error-box" style={{ marginBottom: 16 }}>{detail.error}</div> : null}

      <div className="stack" style={{ gap: 12, marginBottom: 18 }}>
        <ProgressStrip detail={detail} />
        <div className="card" style={{ padding: "0 10px" }}>
          <StageRail detail={detail} />
        </div>
      </div>

      <div className="split">
        <div className="stack" style={{ gap: 16 }}>
          <div className="tabs">
            {tabs
              .filter((item) => {
                if (item.id === "cut" || item.id === "quality") return Boolean(preview) || detail.status === "awaiting_gate_b" || detail.status === "done";
                if (item.id === "delivery") return detail.status === "done" || Boolean(final);
                if (item.id === "review") return Boolean(detail.review);
                return true;
              })
              .map((item) => (
                <button
                  key={item.id}
                  className={`tab ${tab === item.id ? "active" : ""}`}
                  onClick={() => setTab(item.id)}
                >
                  {item.label}
                </button>
              ))}
          </div>

          {tab === "activity" && (
            <div className="card">
              <div className="card-head">
                <div>
                  <div className="card-title">Pipeline activity</div>
                  <div className="card-sub">Every stage is durable — a crash resumes here.</div>
                </div>
              </div>
              <div className="card-pad">
                <LogPanel projectId={detail.id} refreshKey={detail.status} />
              </div>
            </div>
          )}

          {tab === "content" && (
            <div className="stack" style={{ gap: 16 }}>
              <ContentPlanPanel plan={detail.content_plan} score={detail.content_score} />
              <div className="card card-pad">
                <div className="row" style={{ alignItems: "flex-start" }}>
                  <div>
                    <div className="card-title">Hook lab</div>
                    <div className="card-sub">
                      Render the top hooks as 3-second test clips against the approved first
                      frame. Use the winner as the cold open before a full render.
                    </div>
                  </div>
                  <div className="spacer" />
                  <button
                    className="btn btn-primary btn-sm"
                    disabled={hookBusy || !detail.storyboard?.scenes?.[0]?.image}
                    onClick={async () => {
                      setHookBusy(true);
                      try {
                        const result = await api.hookTest(detail.id, 3);
                        notify(`${result.variants.length} hook clips rendered`);
                        await refresh();
                      } catch (error) {
                        notify(String(error), true);
                      } finally {
                        setHookBusy(false);
                      }
                    }}
                  >
                    {hookBusy ? "Rendering…" : "Render top 3 hooks"}
                  </button>
                </div>
                {!detail.storyboard?.scenes?.[0]?.image ? (
                  <p className="tiny faint" style={{ marginBottom: 0, marginTop: 12 }}>
                    Available after keyframes are generated at Gate A.
                  </p>
                ) : null}
                <div className="hook-preview-grid" style={{ marginTop: 14 }}>
                  {detail.artifacts
                    .filter((artifact) => artifact.kind === "hook_variant")
                    .map((artifact) => (
                      <div className="hook-preview" key={artifact.id}>
                        <video src={fileUrl(artifact.path)} controls playsInline />
                        <div className="tiny faint mono" style={{ marginTop: 6 }}>
                          {artifact.scene_id}
                        </div>
                      </div>
                    ))}
                </div>
              </div>
            </div>
          )}

          {tab === "script" && script && (
            <div className="card card-pad">
              <div className="script-hook">
                <div className="score">{script.hook_score?.toFixed(1) ?? "—"}</div>
                <div>
                  <div className="tiny faint" style={{ marginBottom: 4 }}>CHOSEN HOOK</div>
                  <div style={{ fontSize: 17, lineHeight: 1.4, fontWeight: 600 }}>{script.hook}</div>
                  <div className="tiny faint" style={{ marginTop: 8 }}>
                    {script.word_count} words · ~{fmtDuration(script.estimated_seconds)} ·{" "}
                    {script.generated_by}
                  </div>
                </div>
              </div>

              <div className="section-head" style={{ marginTop: 22 }}>
                <h2>Hook variants</h2>
                <span className="count">scored by the critic</span>
              </div>
              <div className="stack" style={{ gap: 8 }}>
                {(script.hooks ?? []).map((hook, index) => (
                  <div
                    className={`hook-option ${hook.text === script.hook ? "selected" : ""}`}
                    key={index}
                  >
                    <div className="hook-score">{hook.score?.toFixed(1)}</div>
                    <div>{hook.text}</div>
                  </div>
                ))}
              </div>

              <div className="section-head" style={{ marginTop: 22 }}>
                <h2>Speech</h2>
                <span className="count">{script.scenes.length} scenes</span>
              </div>
              <div className="scene-list">
                {script.scenes.map((scene, index) => (
                  <div className="scene-row" key={scene.id}>
                    <div className="scene-num">{String(index + 1).padStart(2, "0")}</div>
                    <div className="grow">
                      <div className="scene-cap">{scene.caption}</div>
                      <div className="scene-text">{scene.narration}</div>
                    </div>
                    <div className="scene-dur">{scene.beat}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === "storyboard" && storyboard && (
            <div className="card card-pad">
              <div className="row" style={{ marginBottom: 14 }}>
                <div>
                  <div className="card-title">Storyboard</div>
                  <div className="card-sub">
                    {storyboard.scenes.length} scenes · {fmtDuration(storyboard.total_duration)} ·{" "}
                    {storyboard.width}×{storyboard.height}
                  </div>
                </div>
                <div className="spacer" />
                <div className="pill neutral">{storyboard.template}</div>
              </div>
              <div className="keyframe-grid">
                {storyboard.scenes.map((scene) => (
                  <div className="keyframe" key={scene.id}>
                    {scene.thumb || scene.image ? (
                      <img src={fileUrl(scene.thumb || scene.image)} alt={scene.caption} />
                    ) : (
                      <div style={{ aspectRatio: "9/16", background: "var(--panel-2)" }} />
                    )}
                    <div className="kf-label">{scene.caption}</div>
                  </div>
                ))}
              </div>
              <div className="divider" />
              <div className="scene-list">
                {storyboard.scenes.map((scene, index) => (
                  <SceneRow key={scene.id} scene={scene} index={index} />
                ))}
              </div>
            </div>
          )}

          {tab === "keyframes" && (
            <div className="card card-pad">
              <div className="row" style={{ marginBottom: 14 }}>
                <div>
                  <div className="card-title">Keyframes</div>
                  <div className="card-sub">Generated locally, one per scene.</div>
                </div>
              </div>
              <Keyframes detail={detail} onRegenerate={(scene) => setSceneTarget(scene)} />
            </div>
          )}

          {tab === "brief" && (
            <div className="card card-pad">
              {detail.brief ? (
                <>
                  <div className="row" style={{ marginBottom: 14 }}>
                    <div className="card-title">Research brief</div>
                    <div className="spacer" />
                    <span className={`pill ${detail.brief.verified ? "good" : "review"}`}>
                      <span className="dot" />
                      {detail.brief.verified ? "sourced" : "unverified"}
                    </span>
                  </div>
                  <p style={{ lineHeight: 1.6, color: "var(--muted)" }}>{detail.brief.summary}</p>
                  <div className="card-sub" style={{ marginTop: 10 }}>
                    Angle: <b style={{ color: "var(--text)" }}>{detail.brief.angle}</b>
                  </div>
                  {detail.brief.claims?.length ? (
                    <>
                      <div className="section-head"><h2>Claims</h2></div>
                      {detail.brief.claims.map((claim, index) => (
                        <div className="scene-row" key={index}>
                          <div className="scene-num">{String(index + 1).padStart(2, "0")}</div>
                          <div className="grow">
                            <div className="scene-text">{claim.text}</div>
                            <div className="tiny faint" style={{ marginTop: 4 }}>
                              {claim.source ? (
                                <a href={claim.source} target="_blank" rel="noreferrer" style={{ color: "var(--blue)" }}>
                                  {claim.source}
                                </a>
                              ) : (
                                "no source"
                              )}
                            </div>
                          </div>
                          <div className="scene-dur">{claim.confidence}</div>
                        </div>
                      ))}
                    </>
                  ) : (
                    <p className="tiny faint">
                      No sourced claims. The writer must stay qualitative — no invented numbers.
                    </p>
                  )}
                </>
              ) : (
                <div className="empty">Research has not run yet.</div>
              )}
            </div>
          )}

          {tab === "cut" && (
            <div className="card card-pad">
              <div className="row" style={{ marginBottom: 12 }}>
                <div>
                  <div className="card-title">Preview cut</div>
                  <div className="card-sub">Exactly what the master will be, minus the final encode.</div>
                </div>
                <div className="spacer" />
                {preview ? (
                  <a className="btn btn-sm" href={fileUrl(preview)} target="_blank" rel="noreferrer">
                    Open
                  </a>
                ) : null}
              </div>
              {preview ? (
                <div className="player-wrap">
                  <video
                    src={fileUrl(preview)}
                    controls
                    playsInline
                    poster={
                      storyboard?.scenes[0]?.thumb
                        ? fileUrl(storyboard.scenes[0].thumb)
                        : cover
                          ? fileUrl(cover)
                          : undefined
                    }
                  />
                </div>
              ) : (
                <div className="empty">The cut renders after Gate A.</div>
              )}
              {qc ? (
                <div className="row" style={{ marginTop: 14 }}>
                  <div className={`pill ${qc.passed ? "good" : "review"}`}>
                    <span className="dot" /> QC {qc.score}/100
                  </div>
                  <span className="tiny faint">
                    {qc.items.filter((i) => i.status === "warn").length} warnings ·{" "}
                    {qc.items.filter((i) => i.status === "fail").length} failures
                  </span>
                  <button className="btn btn-sm" style={{ marginLeft: "auto" }} onClick={() => setTab("quality")}>
                    Inspect
                  </button>
                </div>
              ) : null}
            </div>
          )}

          {tab === "quality" && (
            <div className="card">
              <div className="card-head">
                <div>
                  <div className="card-title">Automated QC</div>
                  <div className="card-sub">Codec, loudness, pacing, captions, loop.</div>
                </div>
                <div className="card-actions">
                  {qc ? (
                    <span className={`pill ${qc.passed ? "good" : "review"}`}>
                      <span className="dot" /> {qc.score}/100
                    </span>
                  ) : null}
                </div>
              </div>
              <div className="card-pad">
                <QcList items={qc?.items ?? []} />
                {qc?.metrics ? (
                  <>
                    <div className="divider" />
                    <div className="tiny faint mono">
                      {Object.entries(qc.metrics).map(([key, value]) => (
                        <div key={key} className="sys-row">
                          <span>{key}</span>
                          <b>{String(value)}</b>
                        </div>
                      ))}
                    </div>
                  </>
                ) : null}
              </div>
            </div>
          )}

          {tab === "review" && (
            <div className="card card-pad">
              {detail.review?.error ? (
                <div className="error-box">
                  AI review unavailable: {detail.review.error}
                </div>
              ) : detail.review ? (
                <>
                  <div className="row" style={{ marginBottom: 14 }}>
                    <div>
                      <div className="card-title">Editor review</div>
                      <div className="card-sub">
                        {detail.review.model} watched the cut at 540×960.
                      </div>
                    </div>
                    <div className="spacer" />
                    <span className={`pill ${detail.review.verdict === "ship" ? "good" : "review"}`}>
                      <span className="dot" />
                      {detail.review.verdict ?? "review"}
                    </span>
                  </div>
                  {detail.review.summary ? (
                    <p style={{ lineHeight: 1.6, color: "var(--muted)" }}>{detail.review.summary}</p>
                  ) : null}
                  <div className="section-head"><h2>Timestamped issues</h2></div>
                  <div className="stack" style={{ gap: 10 }}>
                    {(detail.review.issues ?? []).map((issue, index) => (
                      <div className="card card-pad" key={index} style={{ background: "var(--panel-2)" }}>
                        <div className="row">
                          <span className={`pill ${issue.severity === "high" ? "bad" : issue.severity === "medium" ? "review" : "neutral"}`}>
                            {issue.at ?? "—"}
                          </span>
                          <span className="tiny faint" style={{ marginLeft: "auto" }}>
                            {issue.severity}
                          </span>
                        </div>
                        <div style={{ marginTop: 8, lineHeight: 1.5 }}>{issue.issue}</div>
                        {issue.fix ? (
                          <div className="tiny" style={{ color: "var(--good)", marginTop: 6 }}>
                            Fix: {issue.fix}
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                  {(detail.review.top_fixes ?? []).length ? (
                    <>
                      <div className="section-head"><h2>Top fixes</h2></div>
                      <div className="stack" style={{ gap: 8 }}>
                        {(detail.review.top_fixes ?? []).map((fix, index) => (
                          <div className="row" key={index} style={{ alignItems: "flex-start" }}>
                            <div className="scene-num">{String(index + 1).padStart(2, "0")}</div>
                            <div style={{ lineHeight: 1.5 }}>{fix}</div>
                          </div>
                        ))}
                      </div>
                    </>
                  ) : null}
                </>
              ) : (
                <div className="empty">No AI review yet.</div>
              )}
            </div>
          )}

          {tab === "scenes" && storyboard && (
            <div className="card card-pad">
              <div className="row" style={{ marginBottom: 8 }}>
                <div>
                  <div className="card-title">Scenes</div>
                  <div className="card-sub">Regenerate one shot without redoing the reel.</div>
                </div>
              </div>
              {sceneTarget ? (
                <div className="card card-pad" style={{ marginBottom: 14, background: "var(--panel-2)" }}>
                  <div className="card-title" style={{ marginBottom: 8 }}>
                    Regenerate {storyboard.scenes.find((s) => s.id === sceneTarget)?.caption}
                  </div>
                  <textarea
                    placeholder="What should change? e.g. 'warmer light, wider framing, no people'"
                    value={sceneNote}
                    onChange={(event) => setSceneNote(event.target.value)}
                  />
                  <div className="row" style={{ marginTop: 10 }}>
                    <button className="btn btn-primary btn-sm" disabled={busy} onClick={regenerateScene}>
                      Regenerate
                    </button>
                    <button className="btn btn-sm btn-ghost" onClick={() => setSceneTarget(null)}>
                      Cancel
                    </button>
                  </div>
                </div>
              ) : null}
              <div className="scene-list">
                {storyboard.scenes.map((scene, index) => (
                  <SceneRow
                    key={scene.id}
                    scene={scene}
                    index={index}
                    actions={
                      <button className="btn btn-sm" onClick={() => setSceneTarget(scene.id)}>
                        ↻
                      </button>
                    }
                  />
                ))}
              </div>
            </div>
          )}

          {tab === "delivery" && (
            <div className="card card-pad">
              <div className="row" style={{ marginBottom: 12 }}>
                <div>
                  <div className="card-title">Master</div>
                  <div className="card-sub">1080×1920 · H.264 · AAC 48 kHz</div>
                </div>
                <div className="spacer" />
                {final ? (
                  <a
                    className="btn btn-primary"
                    href={downloadUrl(detail.id)}
                    download={`${detail.id}.mp4`}
                  >
                    Download MP4
                  </a>
                ) : null}
              </div>
              {final ? (
                <div className="player-wrap">
                  <video
                    src={fileUrl(final)}
                    controls
                    playsInline
                    poster={
                      cover
                        ? fileUrl(cover)
                        : storyboard?.scenes[0]?.thumb
                          ? fileUrl(storyboard.scenes[0].thumb)
                          : undefined
                    }
                  />
                </div>
              ) : (
                <div className="empty">Master renders after Gate B.</div>
              )}
              {captionText ? (
                <>
                  <div className="section-head"><h2>Caption + hashtags</h2></div>
                  <div className="card card-pad" style={{ background: "var(--panel-2)" }}>
                    <pre style={{ whiteSpace: "pre-wrap", margin: 0, lineHeight: 1.6, fontSize: 12.5 }}>
                      {captionText}
                    </pre>
                  </div>
                  <div className="row" style={{ marginTop: 10 }}>
                    <button
                      className="btn btn-sm"
                      onClick={() => {
                        navigator.clipboard.writeText(captionText);
                        notify("Caption copied");
                      }}
                    >
                      Copy caption
                    </button>
                    <span className="tiny faint">Paste into Instagram / YouTube when you upload.</span>
                  </div>
                </>
              ) : null}
              <div className="section-head"><h2>Files</h2></div>
              <div className="stack" style={{ gap: 6 }}>
                {detail.artifacts
                  .filter((a) => ["final", "preview", "cover", "subtitles", "caption", "hashtags", "manifest"].includes(a.kind))
                  .map((artifact) => (
                    <div className="row tiny" key={artifact.id}>
                      <span className="mono faint" style={{ width: 110 }}>{artifact.kind}</span>
                      <a href={fileUrl(artifact.path)} target="_blank" rel="noreferrer" style={{ color: "var(--blue)" }}>
                        {artifact.path.split("/").slice(-1)[0]}
                      </a>
                    </div>
                  ))}
              </div>
            </div>
          )}
        </div>

        <aside className="aside">
          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 12 }}>Production</div>
            <div className="sys-row"><span>Status</span><b>{STATUS_LABEL[detail.status]}</b></div>
            <div className="sys-row"><span>Stage</span><b>{detail.stage ?? "—"}</b></div>
            <div className="sys-row"><span>Template</span><b>{detail.template}</b></div>
            <div className="sys-row"><span>Duration</span><b>{fmtDuration(storyboard?.total_duration)}</b></div>
            <div className="sys-row"><span>Scenes</span><b>{storyboard?.scenes.length ?? "—"}</b></div>
            <div className="sys-row"><span>Hook score</span><b>{script?.hook_score?.toFixed(1) ?? "—"}</b></div>
            <div className="sys-row"><span>Content score</span><b>{detail.content_score?.total ?? "—"}</b></div>
            <div className="sys-row"><span>Research</span><b>{detail.brief?.verified ? "sourced" : "unverified"}</b></div>
            <div className="sys-row"><span>Created</span><b>{timeAgo(detail.created_at)}</b></div>
            <div className="sys-row"><span>Production time</span><b>{fmtDuration(productionSeconds)}</b></div>
          </div>

          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 12 }}>Review history</div>
            {detail.approvals.length === 0 ? (
              <div className="tiny faint">No decisions yet.</div>
            ) : (
              <div className="stack" style={{ gap: 10 }}>
                {detail.approvals.map((approval) => (
                  <div key={approval.id}>
                    <div className="row">
                      <span className={`pill ${approval.status === "approved" ? "good" : "bad"}`}>
                        <span className="dot" />
                        Gate {approval.gate.toUpperCase()}
                      </span>
                      <span className="tiny faint" style={{ marginLeft: "auto" }}>
                        {timeAgo(approval.created_at)}
                      </span>
                    </div>
                    {approval.feedback ? (
                      <div className="tiny muted" style={{ marginTop: 5, lineHeight: 1.45 }}>
                        “{approval.feedback}”
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 8 }}>Idea</div>
            <div className="tiny muted" style={{ lineHeight: 1.55 }}>{detail.idea}</div>
            {detail.latest_version ? (
              <div className="tiny faint" style={{ marginTop: 10 }}>
                version {detail.latest_version.n}
              </div>
            ) : null}
          </div>
        </aside>
      </div>

      {gate ? (
        <div className="approval-bar">
          <div className="copy">
            <h3>
              {gate === "a" ? "Gate A · Approve the story" : "Gate B · Approve the cut"}
            </h3>
            <p>
              {gate === "a"
                ? "Nothing expensive has been rendered. Check the hook, the scenes and the keyframes."
                : "Watch the cut and skim QC. Approving exports the master and finishes the production."}
            </p>
          </div>
          <textarea
            style={{ width: 330, minHeight: 44, maxHeight: 90 }}
            placeholder="Optional note — what should change?"
            value={feedback}
            onChange={(event) => setFeedback(event.target.value)}
          />
          <button className="btn" disabled={busy} onClick={() => approve("rejected")}>
            Request changes
          </button>
          <button className="btn btn-primary" disabled={busy} onClick={() => approve("approved")}>
            {gate === "a" ? "Approve · render cut" : "Approve · export master"}
          </button>
        </div>
      ) : null}
    </div>
  );
}
