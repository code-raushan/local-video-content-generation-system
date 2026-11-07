import React, { useMemo } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { Palette, Word } from "./types";

export const hexToRgba = (hex: string, alpha: number) => {
  const value = hex.replace("#", "");
  const full =
    value.length === 3 ? value.split("").map((c) => c + c).join("") : value;
  const num = parseInt(full, 16);
  const r = (num >> 16) & 255;
  const g = (num >> 8) & 255;
  const b = num & 255;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
};

type Chunk = { words: Word[]; start: number; end: number };

const chunkWords = (words: Word[]): Chunk[] => {
  const chunks: Chunk[] = [];
  let current: Word[] = [];
  for (const word of words) {
    current.push(word);
    const span = word.end - current[0].start;
    if (
      current.length >= 3 ||
      span >= 1.75 ||
      /[.!?,;:]$/.test(word.word) ||
      word.word.length > 12
    ) {
      chunks.push({ words: current, start: current[0].start, end: word.end });
      current = [];
    }
  }
  if (current.length) {
    chunks.push({
      words: current,
      start: current[0].start,
      end: current[current.length - 1].end,
    });
  }
  return chunks.map((chunk, index) => ({
    ...chunk,
    end: Math.max(chunk.end, chunks[index + 1]?.start ?? chunk.end + 0.5),
  }));
};

/** Distribute the authored caption words across the narration span. */
function captionTimings(caption: string, words: Word[], sceneStart: number) {
  const parts = caption.split(/\s+/).filter(Boolean);
  if (!parts.length) return [];
  const start = words[0]?.start ?? sceneStart;
  const end = words[words.length - 1]?.end ?? sceneStart + 4;
  const weights = parts.map((p) => Math.max(2, p.length));
  const total = weights.reduce((a, b) => a + b, 0);
  const span = Math.max(0.6, end - start);
  let cursor = start;
  return parts.map((text, index) => {
    const width = (span * weights[index]) / total;
    const item = { text, start: cursor, end: cursor + width };
    cursor += width;
    return item;
  });
}

export const Captions: React.FC<{
  words: Word[];
  caption: string;
  palette: Palette;
  safeArea: { top: number; bottom: number };
  beat: string;
  sceneStart: number;
  mode?: string;
}> = ({ words, caption, palette, safeArea, beat, sceneStart, mode = "clean" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = sceneStart + frame / fps;

  const authored = useMemo(() => captionTimings(caption, words, sceneStart), [caption, words, sceneStart]);
  const chunks = useMemo(() => chunkWords(words), [words]);
  if (!authored.length && !chunks.length) return null;

  let wordsToShow: { text: string; start: number; end: number }[] = authored;
  let activeIndex = -1;
  if (wordsToShow.length) {
    for (let i = 0; i < wordsToShow.length; i += 1) {
      if (wordsToShow[i].start <= t + 0.02) activeIndex = i;
    }
    if (activeIndex < 0) activeIndex = 0;
  } else {
    // Fallback: split narration into short cards.
    let index = -1;
    for (let i = 0; i < chunks.length; i += 1) {
      if (chunks[i].start <= t + 0.02) index = i;
    }
    if (index < 0) index = 0;
    wordsToShow = chunks[index].words.map((w) => ({
      text: w.word,
      start: w.start,
      end: w.end,
    }));
    activeIndex = wordsToShow.findIndex((w) => t >= w.start && t < w.end);
    if (activeIndex < 0) activeIndex = 0;
  }

  const first = wordsToShow[0]?.start ?? sceneStart;
  const last = wordsToShow[wordsToShow.length - 1]?.end ?? sceneStart + 4;
  const appear = Math.min(1, Math.max(0, (t - first + 0.15) / 0.24));
  const rise = 14 * (1 - appear);
  const progress = Math.max(0, Math.min(1, (t - first) / Math.max(0.5, last - first)));
  const longest = Math.max(...wordsToShow.map((w) => w.text.length));
  const size = longest > 11 ? 66 : longest > 8 ? 74 : 82;

  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        right: 64,
        bottom: safeArea.bottom + 44,
        display: "flex",
        flexDirection: "column",
        alignItems: "flex-start",
      }}
    >
      {beat && mode !== "clean" ? (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            marginBottom: 16,
            opacity: 0.9,
          }}
        >
          <div
            style={{
              width: 26,
              height: 4,
              backgroundColor: palette.accent,
              borderRadius: 2,
            }}
          />
          <div
            style={{
              fontFamily: '"SF Mono", "JetBrains Mono", monospace',
              fontSize: 19,
              letterSpacing: 4,
              textTransform: "uppercase",
              color: palette.accent,
              fontWeight: 600,
            }}
          >
            {beat}
          </div>
        </div>
      ) : null}

      <div
        style={{
          opacity: appear,
          transform: `translateY(${rise}px)`,
          fontSize: size,
          fontWeight: 900,
          lineHeight: 1.04,
          letterSpacing: -1.6,
          textTransform: "uppercase",
          color: palette.text,
          textShadow: "0 6px 32px rgba(0,0,0,0.62), 0 2px 8px rgba(0,0,0,0.45)",
          maxWidth: 952,
        }}
      >
        {wordsToShow.map((word, i) => (
          <span
            key={`${word.text}-${i}`}
            style={{
              display: "inline-block",
              marginRight: 18,
              marginBottom: 4,
              color: i === activeIndex ? palette.accent : palette.text,
              opacity: i <= activeIndex ? 1 : 0.55,
              transform: i === activeIndex ? "translateY(-3px)" : undefined,
              transition: "none",
            }}
          >
            {word.text}
          </span>
        ))}
      </div>

      {mode !== "clean" ? (
        <div
          style={{
            marginTop: 14,
            width: 220,
            height: 4,
            backgroundColor: hexToRgba(palette.text, 0.16),
            borderRadius: 2,
            overflow: "hidden",
          }}
        >
          <div
            style={{
              width: `${progress * 100}%`,
              height: "100%",
              backgroundColor: palette.accent,
            }}
          />
        </div>
      ) : null}
    </div>
  );
};
