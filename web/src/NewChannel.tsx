import React, { useMemo, useState } from "react";
import { api, Channel } from "./api";

function slugify(value: string) {
  return value.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

export function NewChannel({
  channels,
  notify,
  onCreated,
}: {
  channels: Channel[];
  notify: (message: string, error?: boolean) => void;
  onCreated: (channel: Channel) => void;
}) {
  const source = channels[0]?.slug ?? "tech-ai";
  const [sourceSlug, setSourceSlug] = useState(source);
  const [mode, setMode] = useState<"shorts" | "longform">("shorts");
  const [name, setName] = useState("");
  const [niche, setNiche] = useState("");
  const [positioning, setPositioning] = useState("");
  const [audience, setAudience] = useState("");
  const [tone, setTone] = useState("concrete, skeptical, useful");
  const [pointOfView, setPointOfView] = useState("");
  const [accent, setAccent] = useState("#FF4D2E");
  const [handle, setHandle] = useState("");
  const [busy, setBusy] = useState(false);

  const slug = useMemo(() => slugify(name), [name]);
  const sourceChannel = channels.find((channel) => channel.slug === sourceSlug);

  const create = async () => {
    if (!name.trim() || !slug) return;
    setBusy(true);
    try {
      const channel = await api.createChannel({
        name: name.trim(),
        slug,
        source: sourceSlug,
        niche,
        positioning,
        audience,
        tone,
        point_of_view: pointOfView,
        accent,
        handle: handle.trim() || `@${slug}`,
        mode,
      });
      notify(`Channel “${channel.name}” created`);
      onCreated(channel);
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
          <div className="eyebrow">Channel configuration</div>
          <h1 className="page-title">New channel</h1>
          <p className="page-sub">
            A channel is a reusable brand bundle: niche, audience, positioning, format
            rotation, visual world, voice and cadence. It is not a social login, and
            there is no two-channel limit.
          </p>
        </div>
      </div>

      <div className="form-grid">
        <div className="stack" style={{ gap: 16 }}>
          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 12 }}>1 · Identity</div>
            <div className="channel-form">
              <label className="field field-wide">
                <span>Content type</span>
                <div className="chips" style={{ marginTop: 2 }}>
                  {(["shorts", "longform"] as const).map((value) => (
                    <button
                      key={value}
                      className="chip"
                      style={mode === value ? { borderColor: "var(--accent)", color: "var(--text)" } : undefined}
                      onClick={() => setMode(value)}
                    >
                      {value === "shorts" ? "Reels / Shorts · 9:16" : "Long-form · 16:9"}
                    </button>
                  ))}
                </div>
              </label>
              <label className="field">
                <span>Channel name</span>
                <input
                  value={name}
                  placeholder="e.g. The Operator"
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Slug</span>
                <input value={slug} readOnly placeholder="generated-from-name" />
              </label>
              <label className="field">
                <span>Niche</span>
                <input
                  value={niche}
                  placeholder="e.g. operations, finance, AI infrastructure"
                  onChange={(event) => setNiche(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Handle</span>
                <input
                  value={handle}
                  placeholder={slug ? `@${slug}` : "@yourhandle"}
                  onChange={(event) => setHandle(event.target.value)}
                />
              </label>
            </div>
          </div>

          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 12 }}>2 · Editorial position</div>
            <div className="channel-form">
              <label className="field field-wide">
                <span>Positioning</span>
                <textarea
                  value={positioning}
                  placeholder="What this channel promises, and for whom."
                  onChange={(event) => setPositioning(event.target.value)}
                />
              </label>
              <label className="field field-wide">
                <span>Audience</span>
                <input
                  value={audience}
                  placeholder="e.g. operators, technical founders, investors"
                  onChange={(event) => setAudience(event.target.value)}
                />
              </label>
              <label className="field field-wide">
                <span>Tone</span>
                <input
                  value={tone}
                  placeholder="comma separated: concrete, skeptical, dry-witty"
                  onChange={(event) => setTone(event.target.value)}
                />
              </label>
              <label className="field field-wide">
                <span>Point of view</span>
                <input
                  value={pointOfView}
                  placeholder="The recurring lens, e.g. follow the constraint, not the headline."
                  onChange={(event) => setPointOfView(event.target.value)}
                />
              </label>
            </div>
          </div>

          <div className="card card-pad">
            <div className="card-title" style={{ marginBottom: 12 }}>3 · Brand and baseline</div>
            <div className="channel-form">
              <label className="field">
                <span>Accent</span>
                <div className="row">
                  <input type="color" value={accent} onChange={(event) => setAccent(event.target.value)} />
                  <input value={accent} onChange={(event) => setAccent(event.target.value)} />
                </div>
              </label>
              <label className="field">
                <span>Start from</span>
                <select value={sourceSlug} onChange={(event) => setSourceSlug(event.target.value)}>
                  {channels.map((channel) => (
                    <option key={channel.slug} value={channel.slug}>{channel.name}</option>
                  ))}
                </select>
              </label>
            </div>
            <p className="tiny faint" style={{ marginBottom: 0, marginTop: 12, lineHeight: 1.5 }}>
              The source bundle is copied, then the identity fields above replace its
              brand. You can edit the YAML later under <span className="mono">channels/{slug || "your-slug"}/</span>.
            </p>
          </div>
        </div>

        <div className="stack" style={{ gap: 14, position: "sticky", top: 74 }}>
          <div className="card card-pad">
            <div className="card-title">Preview</div>
            <div className="channel-preview" style={{ borderColor: accent }}>
              <div className="row">
                <span className="swatch" style={{ background: accent }} />
                <b>{name || "New channel"}</b>
              </div>
              <div className="tiny faint" style={{ marginTop: 8 }}>
                {mode === "longform" ? "Long-form · 16:9" : "Reels / Shorts · 9:16"} · {niche || "niche"} · {audience || "audience"}
              </div>
              <div style={{ marginTop: 10, fontSize: 12, lineHeight: 1.5 }}>
                {positioning || "Your positioning appears here."}
              </div>
              <div className="row wrap" style={{ marginTop: 10, gap: 5 }}>
                {(tone || "tone").split(",").filter(Boolean).map((item) => (
                  <span className="pill neutral" key={item}>{item.trim()}</span>
                ))}
              </div>
            </div>
            <div className="tiny faint" style={{ marginTop: 12, lineHeight: 1.5 }}>
              Template pool: {sourceChannel?.templates.length ?? 0} formats
              <br />
              Default length: {sourceChannel?.defaults?.target_seconds ?? 24}s
            </div>
            <button
              className="btn btn-primary"
              style={{ width: "100%", justifyContent: "center", marginTop: 16 }}
              disabled={busy || !name.trim() || !slug}
              onClick={create}
            >
              {busy ? "Creating…" : "Create channel"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
