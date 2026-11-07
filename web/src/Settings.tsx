import React, { useEffect, useState } from "react";
import {
  api,
  duration,
  ModelStatus,
  StudioSettings,
  Telemetry,
} from "./api";

export function Settings({
  notify,
}: {
  notify: (message: string, error?: boolean) => void;
}) {
  const [settings, setSettings] = useState<StudioSettings | null>(null);
  const [models, setModels] = useState<ModelStatus | null>(null);
  const [telemetry, setTelemetry] = useState<Telemetry | null>(null);
  const [busyModel, setBusyModel] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    try {
      const [s, m, t] = await Promise.all([api.settings(), api.models(), api.telemetry()]);
      setSettings(s);
      setModels(m);
      setTelemetry(t);
    } catch (error) {
      notify(String(error), true);
    }
  };

  useEffect(() => {
    load();
    const timer = window.setInterval(() => {
      if (models?.installing) load();
    }, 4000);
    return () => window.clearInterval(timer);
  }, [models?.installing]);

  const saveAutomation = async (patch: Partial<StudioSettings["automation"]>) => {
    if (!settings) return;
    const automation = { ...settings.automation, ...patch };
    setSettings({ ...settings, automation });
    setSaving(true);
    try {
      const saved = await api.saveSettings({ automation });
      setSettings(saved);
      notify("Settings saved");
    } catch (error) {
      notify(String(error), true);
    } finally {
      setSaving(false);
    }
  };

  const install = async (id: string) => {
    setBusyModel(id);
    try {
      await api.installModel(id);
      notify("Model download started");
      await load();
    } catch (error) {
      notify(String(error), true);
    } finally {
      setBusyModel(null);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">Studio configuration</div>
          <h1 className="page-title">Settings</h1>
          <p className="page-sub">
            Models, automation, remote access and production telemetry. Changes are saved
            to <span className="mono">var/settings.yaml</span>.
          </p>
        </div>
        <div className="page-actions">
          <span className={`pill ${saving ? "live" : "good"}`}>
            <span className="dot" />
            {saving ? "Saving" : "Local only"}
          </span>
        </div>
      </div>

      <div className="settings-grid">
        <section className="card card-pad">
          <div className="card-head" style={{ padding: 0, border: 0 }}>
            <div>
              <div className="card-title">Automation</div>
              <div className="card-sub">Background work is off by default.</div>
            </div>
          </div>
          <div className="stack" style={{ marginTop: 18, gap: 14 }}>
            <label className="setting-row">
              <span>
                <b>Nightly production queue</b>
                <span className="tiny faint">
                  Enqueue a batch at the configured hour. The studio daemon must be running.
                </span>
              </span>
              <span className="switch">
                <input
                  type="checkbox"
                  checked={settings?.automation.nightly_enabled ?? false}
                  onChange={(event) => saveAutomation({ nightly_enabled: event.target.checked })}
                />
                <i />
              </span>
            </label>

            <label className="setting-row">
              <span>
                <b>Nightly hour</b>
                <span className="tiny faint">Local time, 24-hour clock.</span>
              </span>
              <select
                value={settings?.automation.nightly_hour ?? 1}
                onChange={(event) => saveAutomation({ nightly_hour: Number(event.target.value) })}
                style={{ width: 110 }}
              >
                {Array.from({ length: 24 }, (_, hour) => (
                  <option key={hour} value={hour}>
                    {String(hour).padStart(2, "0")}:00
                  </option>
                ))}
              </select>
            </label>

            <label className="setting-row">
              <span>
                <b>Telegram approvals</b>
                <span className="tiny faint">
                  Optional. Requires STUDIO_TELEGRAM_TOKEN and STUDIO_TELEGRAM_CHAT.
                </span>
              </span>
              <span className="switch">
                <input
                  type="checkbox"
                  checked={settings?.automation.telegram_enabled ?? false}
                  onChange={(event) => saveAutomation({ telegram_enabled: event.target.checked })}
                />
                <i />
              </span>
            </label>
          </div>
        </section>

        <section className="card card-pad">
          <div className="card-head" style={{ padding: 0, border: 0 }}>
            <div>
              <div className="card-title">Models</div>
              <div className="card-sub">
                {models ? `${models.disk_free_gb} GB free on this Mac` : "Checking local weights…"}
              </div>
            </div>
            <div className="card-actions">
              <button className="btn btn-sm btn-ghost" onClick={load}>
                Refresh
              </button>
            </div>
          </div>
          <div className="model-list">
            {(models?.models ?? []).map((model) => {
              const installing = models?.installing === model.id || busyModel === model.id;
              return (
                <div className="model-row" key={model.id}>
                  <div className="model-icon">{model.kind.slice(0, 1).toUpperCase()}</div>
                  <div className="grow">
                    <div className="row">
                      <b>{model.name}</b>
                      <span className={`pill ${model.installed ? "good" : "neutral"}`}>
                        <span className="dot" />
                        {model.installed ? "Installed" : installing ? "Installing" : "Missing"}
                      </span>
                    </div>
                    <div className="tiny faint" style={{ marginTop: 4 }}>
                      {model.note}
                    </div>
                    <div className="tiny faint" style={{ marginTop: 4 }}>
                      {model.installed
                        ? `${model.installed_gb.toFixed(1)} GB on disk`
                        : `${model.size_gb.toFixed(1)} GB download`}
                    </div>
                  </div>
                  <button
                    className={`btn btn-sm ${model.installed ? "" : "btn-primary"}`}
                    disabled={model.installed || installing || Boolean(models?.installing)}
                    onClick={() => install(model.id)}
                  >
                    {model.installed ? "Ready" : installing ? "Downloading…" : "Install"}
                  </button>
                </div>
              );
            })}
          </div>
          {models?.installing ? (
            <div className="tiny faint" style={{ marginTop: 12 }}>
              Download log: <span className="mono">var/logs/models.log</span>
            </div>
          ) : null}
        </section>

        <section className="card card-pad">
          <div className="card-head" style={{ padding: 0, border: 0 }}>
            <div>
              <div className="card-title">Stage timings</div>
              <div className="card-sub">From completed jobs in the local database.</div>
            </div>
          </div>
          <div className="data-table" style={{ marginTop: 16 }}>
            <div className="data-head">
              <span>Stage</span><span>Runs</span><span>Avg</span><span>P95</span>
            </div>
            {Object.entries(telemetry?.stages ?? {}).map(([stage, row]) => (
              <div className="data-row" key={stage}>
                <span className="mono">{stage}</span>
                <span>{row.count}</span>
                <span>{duration(row.avg_seconds)}</span>
                <span>{duration(row.p95_seconds)}</span>
              </div>
            ))}
            {!telemetry?.jobs ? <div className="empty">No completed jobs yet.</div> : null}
          </div>
        </section>

        <section className="card card-pad">
          <div className="card-head" style={{ padding: 0, border: 0 }}>
            <div>
              <div className="card-title">Remote access</div>
              <div className="card-sub">Tailscale + HTTP Basic auth, no port forwarding.</div>
            </div>
          </div>
          <div className="stack" style={{ marginTop: 16, gap: 12 }}>
            <div className="code-block">
              <div>STUDIO_WEB_USER=studio</div>
              <div>STUDIO_WEB_PASSWORD=choose-a-long-password</div>
            </div>
            <div className="code-block">
              <div>./scripts/install-daemon.sh 8787</div>
              <div>./scripts/install-nightly.sh</div>
              <div>tailscale serve --bg 8787</div>
            </div>
            <p className="tiny faint" style={{ margin: 0, lineHeight: 1.6 }}>
              Set both auth variables in <span className="mono">.env</span> before exposing
              the studio. Without them the API stays open on localhost only.
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
