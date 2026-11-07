import React from "react";
import { ContentPlan, ContentScore, duration } from "./api";

const scoreTone = (score: number, max = 10) => {
  const pct = score / Math.max(1, max);
  if (pct >= 0.75) return "good";
  if (pct >= 0.55) return "warn";
  return "bad";
};

const scoreLabel = (score: number, max = 10) => `${score.toFixed(1)}/${max}`;

export function ContentPlanPanel({
  plan,
  score,
}: {
  plan: ContentPlan | null;
  score: ContentScore | null;
}) {
  if (!plan) {
    return (
      <div className="card card-pad">
        <div className="card-title">Content plan</div>
        <p className="page-sub" style={{ marginBottom: 0 }}>
          This production has not reached the planning stage yet. The writer will build the
          promise, hook variants, retention map and shot plan before drafting the script.
        </p>
      </div>
    );
  }

  const topHook = plan.hooks?.[0];

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="card card-pad">
        <div className="row" style={{ alignItems: "flex-start" }}>
          <div>
            <div className="row">
              <span className="pill neutral">{plan.format}</span>
              <span className="pill neutral">{plan.generated_by}</span>
            </div>
            <h2 style={{ margin: "10px 0 4px", fontSize: 20 }}>Content plan</h2>
            <p className="page-sub" style={{ margin: 0 }}>
              The strategy the script has to execute. Gate A shows whether the cut still
              delivers this promise.
            </p>
          </div>
          <div className="spacer" />
          {score ? (
            <div className={`content-score ${scoreTone(score.total, 100)}`}>
              <div className="content-score-value">{score.total}</div>
              <div className="content-score-label">content score</div>
            </div>
          ) : null}
        </div>

        <div className="content-grid" style={{ marginTop: 20 }}>
          {[
            ["Promise", plan.promise, "What the viewer gets by the end"],
            ["Tension", plan.tension, "What the obvious story misses"],
            ["Open loop", plan.open_loop, "The question planted in the first 3s"],
            ["Payoff", plan.payoff, "The answer, before the loop"],
            ["Loop line", plan.loop_line, "The last line that restarts the first"],
            ["Comment prompt", plan.comment_prompt, "Low-friction reason to reply"],
          ].map(([label, value, note]) => (
            <div className="content-cell" key={label}>
              <div className="tiny faint">{label}</div>
              <div className="content-cell-value">{value || "—"}</div>
              <div className="tiny faint">{note}</div>
            </div>
          ))}
        </div>

        <div className="row wrap" style={{ marginTop: 16, gap: 8 }}>
          <span className="tiny faint">Share trigger</span>
          <span className="pill neutral">{plan.share_trigger || "—"}</span>
          <span className="tiny faint" style={{ marginLeft: 10 }}>Save trigger</span>
          <span className="pill neutral">{plan.save_trigger || "—"}</span>
          <span className="tiny faint" style={{ marginLeft: 10 }}>Tone</span>
          <span className="pill neutral">{plan.tone || "—"}</span>
        </div>
      </div>

      {score ? (
        <div className="card card-pad">
          <div className="row">
            <div>
              <div className="card-title">Score breakdown</div>
              <div className="card-sub">
                A quality gate, not a virality prediction. Fix the lowest dimensions first.
              </div>
            </div>
            <div className="spacer" />
            <span className={`pill ${score.passed ? "good" : "warn"}`}>
              <span className="dot" /> {score.passed ? "Passes" : "Needs work"}
            </span>
          </div>

          <div className="dimension-list" style={{ marginTop: 16 }}>
            {score.dimensions.map((dimension) => (
              <div className="dimension" key={dimension.id}>
                <div className="dimension-head">
                  <span>{dimension.label}</span>
                  <span className="mono faint">{scoreLabel(dimension.score, dimension.max_score)}</span>
                </div>
                <div className="dimension-track">
                  <div
                    className={`dimension-fill ${scoreTone(dimension.score, dimension.max_score)}`}
                    style={{ width: `${(dimension.score / Math.max(1, dimension.max_score)) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>

          {score.issues.length || score.fixes.length ? (
            <div className="content-notes">
              {score.issues.length ? (
                <div>
                  <div className="tiny faint" style={{ marginBottom: 6 }}>ISSUES</div>
                  <ul>
                    {score.issues.map((issue, index) => <li key={index}>{issue}</li>)}
                  </ul>
                </div>
              ) : null}
              {score.fixes.length ? (
                <div>
                  <div className="tiny faint" style={{ marginBottom: 6 }}>FIXES</div>
                  <ul>
                    {score.fixes.map((fix, index) => <li key={index}>{fix}</li>)}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="content-two">
        <div className="card card-pad">
          <div className="row">
            <div>
              <div className="card-title">Hook variants</div>
              <div className="card-sub">
                {plan.hooks.length} angles. The top hook is the default; the rest are tests.
              </div>
            </div>
            {topHook ? <div className="hook-score">{topHook.score.toFixed(1)}</div> : null}
          </div>
          <div className="stack content-hooks-list" style={{ gap: 8, marginTop: 14 }}>
            {plan.hooks.map((hook, index) => (
              <div className={`content-hook ${index === 0 ? "selected" : ""}`} key={`${hook.text}-${index}`}>
                <div className="hook-score">{hook.score.toFixed(1)}</div>
                <div className="grow">
                  <div style={{ fontWeight: 600 }}>{hook.spoken || hook.text}</div>
                  <div className="tiny faint" style={{ marginTop: 4 }}>
                    {hook.type}
                    {hook.on_screen ? ` · ${hook.on_screen}` : ""}
                  </div>
                  {hook.rationale ? (
                    <div className="tiny faint" style={{ marginTop: 4 }}>{hook.rationale}</div>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card card-pad">
          <div className="card-title">Retention map</div>
          <div className="card-sub">What changes for the viewer, and when.</div>
          <div className="content-timeline" style={{ marginTop: 14 }}>
            {plan.retention.map((beat, index) => (
              <div className="timeline-row" key={`${beat.at}-${index}`}>
                <div className="timeline-time">{duration(beat.at)}</div>
                <div className="timeline-dot" />
                <div className="grow">
                  <div className="row">
                    <b>{beat.purpose}</b>
                    <span className="tiny faint">{beat.viewer_question}</span>
                  </div>
                  <div className="tiny faint" style={{ marginTop: 3 }}>
                    {beat.new_information}
                    {beat.visual_change ? ` · ${beat.visual_change}` : ""}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card card-pad">
        <div className="card-title">Shot plan</div>
        <div className="card-sub">One job per shot, with a deliberate visual rhythm.</div>
        <div className="data-table" style={{ marginTop: 14 }}>
          <div className="data-head shot-head">
            <span>Scene</span><span>Size</span><span>Camera</span><span>Purpose</span><span>Interrupt</span>
          </div>
          {plan.shots.map((shot) => (
            <div className="data-row shot-row" key={shot.scene_id}>
              <span className="mono">{shot.scene_id}</span>
              <span>{shot.shot_size}</span>
              <span>{shot.camera_move}</span>
              <span>{shot.purpose || "—"}</span>
              <span>{shot.pattern_interrupt || "none"}</span>
            </div>
          ))}
        </div>
        {plan.claim_notes.length ? (
          <div className="tiny faint" style={{ marginTop: 12, lineHeight: 1.5 }}>
            <b>Claim notes:</b> {plan.claim_notes.join(" · ")}
          </div>
        ) : null}
      </div>
    </div>
  );
}
