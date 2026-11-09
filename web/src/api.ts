export type Job = {
  id: number;
  project_id: string;
  stage: string;
  seq: number;
  status: "pending" | "running" | "done" | "failed" | "waiting" | "rejected";
  progress: number;
  message: string;
  error?: string | null;
  started_at?: string | null;
  ended_at?: string | null;
};

export type Artifact = {
  id: number;
  stage: string;
  scene_id: string | null;
  kind: string;
  path: string;
  meta: Record<string, unknown>;
};

export type Approval = {
  id: number;
  gate: string;
  status: "approved" | "rejected";
  feedback: string;
  created_at: string;
};

export type Scene = {
  id: string;
  index: number;
  start: number;
  duration: number;
  narration: string;
  caption: string;
  beat: string;
  visual_type: "still" | "ai_video";
  image_prompt: string;
  motion_prompt: string;
  transition: string;
  shot_size?: string;
  camera_move?: string;
  purpose?: string;
  pattern_interrupt?: string;
  words: { word: string; start: number; end: number }[];
  image?: string | null;
  thumb?: string | null;
  clip?: string | null;
};

export type Storyboard = {
  title: string;
  hook: string;
  total_duration: number;
  width: number;
  height: number;
  fps: number;
  caption_mode?: string;
  scenes: Scene[];
  brand?: { safe_area?: { top: number; bottom: number }; palette?: Record<string, string> };
  template?: string;
};

export type ScriptScene = {
  id: string;
  narration: string;
  caption: string;
  beat: string;
  visual: string;
  visual_type: string;
};

export type Script = {
  title: string;
  hook: string;
  hooks: { text: string; score: number; rationale?: string }[];
  hook_score: number;
  thesis: string;
  cta: string;
  word_count: number;
  estimated_seconds: number;
  generated_by: string;
  scenes: ScriptScene[];
};


export type HookVariant = {
  text: string;
  spoken: string;
  type: string;
  on_screen: string;
  first_frame: string;
  scores: Record<string, number>;
  score: number;
  rationale: string;
};

export type RetentionBeat = {
  at: number;
  purpose: string;
  viewer_question: string;
  new_information: string;
  visual_change: string;
  audio_change: string;
};

export type ShotPlan = {
  scene_id: string;
  shot_size: string;
  camera_move: string;
  subject: string;
  purpose: string;
  lighting: string;
  pattern_interrupt: string;
};

export type ContentPlan = {
  format: string;
  audience: string;
  promise: string;
  tension: string;
  open_loop: string;
  payoff: string;
  loop_line: string;
  share_trigger: string;
  save_trigger: string;
  comment_prompt: string;
  tone: string;
  hooks: HookVariant[];
  retention: RetentionBeat[];
  shots: ShotPlan[];
  claim_notes: string[];
  generated_by: string;
};

export type ScoreDimension = {
  id: string;
  label: string;
  score: number;
  max_score: number;
  note: string;
};

export type ContentScore = {
  total: number;
  dimensions: ScoreDimension[];
  issues: string[];
  fixes: string[];
  passed: boolean;
  generated_by: string;
};

export type Brief = {
  topic: string;
  angle: string;
  summary: string;
  verified: boolean;
  notes: string[];
  claims: { text: string; source?: string | null; confidence: string }[];
  sources: string[];
  generated_by: string;
};

export type QCItem = {
  id: string;
  label: string;
  status: "pass" | "warn" | "fail";
  detail?: string;
  value?: string | null;
};

export type QCReport = {
  passed: boolean;
  score: number;
  items: QCItem[];
  metrics: Record<string, unknown>;
  generated_at: string;
};

export type Project = {
  id: string;
  slug: string;
  channel: string;
  title: string;
  idea: string;
  template: string;
  mode?: "shorts" | "longform";
  status: string;
  stage?: string | null;
  error?: string | null;
  created_at: string;
  updated_at: string;
  options: Record<string, unknown>;
  progress?: number;
  final?: string | null;
  cover?: string | null;
  thumb?: string | null;
};

export type ProjectDetail = Project & {
  jobs: Job[];
  artifacts: Artifact[];
  approvals: Approval[];
  latest_version?: { n: number; script: Script; storyboard: Storyboard } | null;
  brief: Brief | null;
  script: Script | null;
  content_plan: ContentPlan | null;
  content_score: ContentScore | null;
  storyboard: Storyboard | null;
  qc: QCReport | null;
  review?: { model?: string; verdict?: string; summary?: string; issues?: {at?: string; severity?: string; issue?: string; fix?: string}[]; top_fixes?: string[]; error?: string } | null;
  chapters: { stage: string; label: string; order: number }[];
};

export type Idea = {
  title: string;
  angle: string;
  hook: string;
  promise?: string;
  tension?: string;
  hook_type?: string;
  why_it_works: string;
  score: number;
  format: string;
};

export type Channel = {
  slug: string;
  name: string;
  niche: string;
  positioning: string;
  audience: string;
  tone: string[];
  palette?: Record<string, string>;
  handle?: string;
  templates: { id: string; name: string; description: string }[];
  defaults?: { target_seconds?: number; template_pool?: string[] };
  content?: Record<string, unknown>;
  autonomy?: Record<string, unknown>;
  error?: string;
};


export type PerformanceRow = {
  id: number;
  project_id: string;
  title: string;
  channel: string;
  template: string;
  platform: string;
  posted_at: string;
  views: number;
  three_sec_views: number;
  watch_seconds: number;
  avg_watch_pct: number;
  likes: number;
  comments: number;
  shares: number;
  saves: number;
  follows: number;
  notes: string;
  three_sec_rate: number;
  share_rate: number;
  save_rate: number;
  follow_rate: number;
};

export type PerformanceGroup = {
  value: string;
  n: number;
  views_median: number;
  three_sec_rate: number;
  avg_watch_pct: number;
  share_rate: number;
  save_rate: number;
  follow_rate: number;
};

export type PerformanceOverview = {
  rows: PerformanceRow[];
  baseline: { posts: number; needs_baseline: boolean; hint?: string; summary?: Record<string, number> };
  learn: { total_posts: number; groups: Record<string, PerformanceGroup[]> };
};

export type Health = {
  ok: boolean;
  version: string;
  backends: Record<string, string>;
  runner: { current: string | null; queued: number; paused: boolean };
  system: {
    free_gb: number;
    available_ram_gb: number;
    remotion: boolean;
    ffmpeg: boolean;
  };
};

export type StudioEvent = {
  id: number;
  ts: string;
  level: string;
  stage: string | null;
  message: string;
};


export type AutomationSettings = {
  nightly_enabled: boolean;
  nightly_hour: number;
  telegram_enabled: boolean;
};

export type StudioSettings = {
  automation: AutomationSettings;
  backends: Record<string, string>;
  render: Record<string, number>;
  safety?: Record<string, unknown>;
};

export type ModelInfo = {
  id: string;
  name: string;
  kind: string;
  size_gb: number;
  installed_gb: number;
  note: string;
  installed: boolean;
};

export type ModelStatus = {
  models: ModelInfo[];
  installing: string | null;
  state: Record<string, unknown>;
  disk_free_gb: number;
};

export type TelemetryRow = {
  count: number;
  avg_seconds: number;
  p95_seconds: number;
  last_seconds: number;
};

export type Telemetry = {
  stages: Record<string, TelemetryRow>;
  channels: Record<string, TelemetryRow>;
  jobs: number;
};

export const API = "/api";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `${response.status}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  health: () => req<Health>("/health"),
  channels: () => req<Channel[]>("/channels"),
  projects: () => req<Project[]>("/projects?limit=60"),
  ideas: (channel: string, n = 6) =>
    req<{ ideas: Idea[] }>(`/ideas?channel=${encodeURIComponent(channel)}&n=${n}`),
  calendar: (channel: string, days = 7, refresh = false) =>
    req<{ channel: string; start_date: string; days: number; ideas: (Idea & { date: string })[] }>(
      `/calendar?channel=${encodeURIComponent(channel)}&days=${days}${refresh ? "&refresh=true" : ""}`,
    ),
  createChannel: (body: Record<string, unknown>) =>
    req<Channel>("/channels", { method: "POST", body: JSON.stringify(body) }),
  project: (id: string) => req<ProjectDetail>(`/projects/${id}`),
  events: (id: string, after: number) =>
    req<{ events: StudioEvent[]; last: number }>(`/projects/${id}/events?after=${after}`),
  create: (body: {
    channel: string;
    idea: string;
    template?: string;
    options?: Record<string, unknown>;
    start?: boolean;
  }) => req<ProjectDetail>("/projects", { method: "POST", body: JSON.stringify(body) }),
  approve: (id: string, gate: string, decision: string, feedback: string) =>
    req<ProjectDetail>(`/projects/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ gate, decision, feedback }),
    }),
  revise: (id: string, scope: string, feedback: string) =>
    req<ProjectDetail>(`/projects/${id}/revise`, {
      method: "POST",
      body: JSON.stringify({ scope, feedback }),
    }),
  resume: (id: string) =>
    req<ProjectDetail>(`/projects/${id}/resume`, { method: "POST" }),
  pause: () => req<{ paused: boolean }>("/system/pause", { method: "POST" }),
  unpause: () => req<{ paused: boolean }>("/system/resume", { method: "POST" }),
  deleteProject: (id: string) => req<{ ok: boolean }>(`/projects/${id}`, { method: "DELETE" }),
  hookTest: (id: string, limit = 3) =>
    req<{ ok: boolean; variants: { id: string; text: string; spoken: string; score: number; type: string; video: string; wav: string }[] }>(
      `/projects/${id}/hook-test?limit=${limit}`,
      { method: "POST" },
    ),
  settings: () => req<StudioSettings>("/settings"),
  saveSettings: (data: Record<string, unknown>) =>
    req<StudioSettings>("/settings", { method: "PUT", body: JSON.stringify({ data }) }),
  models: () => req<ModelStatus>("/models"),
  installModel: (id: string) =>
    req<Record<string, unknown>>(`/models/${id}/install`, { method: "POST" }),
  telemetry: () => req<Telemetry>("/telemetry"),
  performance: () => req<PerformanceOverview>("/performance"),
  addPerformance: (body: Record<string, unknown>) =>
    req<Record<string, unknown>>("/performance", { method: "POST", body: JSON.stringify(body) }),
};

export const fileUrl = (path?: string | null) =>
  path ? `${API}/file?path=${encodeURIComponent(path)}` : "";

export const downloadUrl = (id: string) => `${API}/projects/${id}/download`;

export const STATUS_LABEL: Record<string, string> = {
  draft: "Draft",
  queued: "Queued",
  running: "Running",
  awaiting_gate_a: "Review · script",
  awaiting_gate_b: "Review · cut",
  done: "Ready",
  failed: "Failed",
  rejected: "Changes requested",
};

export const STATUS_TONE: Record<string, "neutral" | "live" | "review" | "good" | "bad"> = {
  draft: "neutral",
  queued: "live",
  running: "live",
  awaiting_gate_a: "review",
  awaiting_gate_b: "review",
  done: "good",
  failed: "bad",
  rejected: "bad",
};

export const STAGE_LABELS: Record<string, string> = {
  research: "Research",
  script: "Script",
  voice: "Narration",
  align: "Timing",
  storyboard: "Storyboard",
  stills: "Keyframes",
  gate_a: "Review A",
  motion: "Motion",
  music: "Music",
  sfx: "Sound design",
  assemble: "Edit",
  qc: "Quality check",
  review: "AI review",
  gate_b: "Review B",
  master: "Master",
};

export const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function timeAgo(iso?: string | null): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const seconds = Math.max(0, Math.round((Date.now() - then) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)}h ago`;
  return `${Math.round(seconds / 86400)}d ago`;
}

export function duration(seconds?: number): string {
  if (!seconds || seconds <= 0) return "—";
  return seconds < 60 ? `${seconds.toFixed(1)}s` : `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
}

export function artifact(detail: ProjectDetail | null, stage: string, kind?: string, scene?: string) {
  if (!detail) return null;
  return (
    detail.artifacts.find(
      (a) =>
        a.stage === stage &&
        (kind ? a.kind === kind : true) &&
        (scene ? a.scene_id === scene : true),
    ) ?? null
  );
}
