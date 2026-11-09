export type Word = { word: string; start: number; end: number };

export type Scene = {
  id: string;
  index: number;
  start: number;
  duration: number;
  narration: string;
  caption: string;
  beat: string;
  visualType: "still" | "ai_video";
  image?: string | null;
  imageB?: string | null;
  clip?: string | null;
  transition: "cut" | "fade" | "wipe" | "zoom";
  shotSize?: "wide" | "medium" | "close" | "macro" | string;
  cameraMove?: string;
  patternInterrupt?: string;
  chapter?: string;
  chapterTitle?: string;
  visualMode?: string;
  callouts?: string[];
  words: Word[];
};

export type Palette = {
  bg: string;
  panel: string;
  text: string;
  muted: string;
  accent: string;
  accent2: string;
  line: string;
};

export type ReelProps = {
  width: number;
  height: number;
  fps: number;
  duration: number;
  title: string;
  hook: string;
  handle: string;
  channel: string;
  palette: Palette;
  scenes: Scene[];
  loopImage?: string | null;
  captionMode?: "clean" | "editorial" | "documentary" | string;
  mode?: "shorts" | "longform" | string;
  safeArea: { top: number; bottom: number };
  audio: { mix?: string | null };
};

export const defaultProps: ReelProps = {
  width: 1080,
  height: 1920,
  fps: 30,
  duration: 6,
  title: "Preview",
  hook: "A short vertical video",
  handle: "@studio",
  channel: "Studio",
  palette: {
    bg: "#07080A",
    panel: "#101216",
    text: "#F5F3EE",
    muted: "#8A8F98",
    accent: "#FF4D2E",
    accent2: "#F2C14E",
    line: "#23262D",
  },
  captionMode: "clean",
  scenes: [
    {
      id: "scene_01",
      index: 0,
      start: 0,
      duration: 6,
      narration: "A short vertical video made locally.",
      caption: "MADE LOCALLY",
      beat: "hook",
      visualType: "still",
      image: null,
      clip: null,
      transition: "fade",
      shotSize: "wide",
      cameraMove: "push_in",
      patternInterrupt: "none",
      words: [
        { word: "A", start: 0, end: 0.2 },
        { word: "short", start: 0.2, end: 0.6 },
        { word: "vertical", start: 0.6, end: 1.1 },
        { word: "video", start: 1.1, end: 1.6 },
      ],
    },
  ],
  safeArea: { top: 220, bottom: 320 },
  audio: { mix: null },
};
