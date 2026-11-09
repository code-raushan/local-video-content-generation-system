import React from "react";
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  Video,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT } from "./Reel";
import { ReelProps } from "./types";

const SERIF = 'Georgia, "Iowan Old Style", "Times New Roman", serif';

const Grain: React.FC<{ opacity?: number }> = ({ opacity = 0.045 }) => (
  <svg style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity, mixBlendMode: "overlay", pointerEvents: "none" }}>
    <filter id="doc-grain">
      <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves={3} stitchTiles="stitch" />
    </filter>
    <rect width="100%" height="100%" filter="url(#doc-grain)" />
  </svg>
);

const DocumentaryScene: React.FC<{
  scene: ReelProps["scenes"][number];
  index: number;
  isFirst: boolean;
  isChapterStart: boolean;
  hook: string;
  safeArea: { top: number; bottom: number };
}> = ({ scene, index, isFirst, isChapterStart, hook, safeArea }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const progress = frame / Math.max(1, durationInFrames - 1);
  const scale = interpolate(progress, [0, 1], index % 2 ? [1.015, 1.075] : [1.075, 1.015], {
    easing: Easing.bezier(0.22, 0.1, 0.28, 1),
  });
  const chapterOpacity = isChapterStart
    ? interpolate(frame, [0, 12, Math.round(fps * 4.6), Math.round(fps * 5.3)], [0, 1, 1, 0], {
        extrapolateLeft: "clamp", extrapolateRight: "clamp",
      })
    : 0;
  const hookOpacity = isFirst
    ? interpolate(frame, [0, 8, Math.round(fps * 4.4), Math.round(fps * 5.2)], [0, 1, 1, 0], {
        extrapolateLeft: "clamp", extrapolateRight: "clamp",
      })
    : 0;
  const hookLine = hook.length > 170
    ? `${hook.slice(0, 167).replace(/\s+\S*$/, "")}…`
    : hook;

  return (
    <AbsoluteFill style={{ backgroundColor: "#050607" }}>
      {scene.clip ? (
        <AbsoluteFill style={{ transform: `scale(${scale})` }}>
          <Video muted loop src={staticFile(scene.clip)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </AbsoluteFill>
      ) : scene.image ? (
        <AbsoluteFill style={{ transform: `scale(${scale})` }}>
          <Img src={staticFile(scene.image)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </AbsoluteFill>
      ) : null}
      <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(4,5,6,.25) 0%, transparent 38%, rgba(4,5,6,.72) 76%, rgba(4,5,6,.96) 100%)" }} />
      <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 42%, transparent 30%, rgba(4,5,6,.4) 100%)" }} />
      <Grain />

      {/* Field Atlas grammar: plate label, coordinate grid and an index panel. */}
      <div style={{ position: "absolute", inset: 0, opacity: 0.18, pointerEvents: "none", backgroundImage: "linear-gradient(rgba(232,197,71,.22) 1px, transparent 1px), linear-gradient(90deg, rgba(232,197,71,.22) 1px, transparent 1px)", backgroundSize: "96px 96px" }} />
      <div style={{ position: "absolute", top: 26, right: 30, fontFamily: '"SF Mono", monospace', fontSize: 11, letterSpacing: 2.6, color: "rgba(232,197,71,.8)", textTransform: "uppercase" }}>
        Field Atlas · {scene.visualMode || "plate"}
      </div>
      <div style={{ position: "absolute", left: 30, top: 26, fontFamily: '"SF Mono", monospace', fontSize: 11, letterSpacing: 2.2, color: "rgba(244,240,230,.52)" }}>
        PLATE {scene.chapter?.replace("chapter_", "") || "01"}
      </div>

      {isChapterStart ? (
        <div style={{ position: "absolute", left: safeArea.top, top: safeArea.top, opacity: chapterOpacity }}>
          <div style={{ width: 54, height: 3, background: "#e8c547", marginBottom: 16 }} />
          <div style={{ fontFamily: '"SF Mono", monospace', fontSize: 15, letterSpacing: 4, textTransform: "uppercase", color: "#e8c547" }}>
            Chapter {scene.chapter?.replace("chapter_", "") ?? ""}
          </div>
          <div style={{ fontFamily: SERIF, fontSize: 56, lineHeight: 1.05, color: "#f4f0e6", marginTop: 8, maxWidth: 1000 }}>
            {scene.chapterTitle}
          </div>
        </div>
      ) : null}

      {isFirst ? (
        <div style={{ position: "absolute", left: safeArea.top, right: safeArea.top, bottom: safeArea.bottom + 110, display: "flex", alignItems: "flex-end", opacity: hookOpacity }}>
          <div style={{ fontFamily: SERIF, fontSize: 50, lineHeight: 1.08, letterSpacing: -0.7, color: "#f4f0e6", maxWidth: 1180, textShadow: "0 8px 40px rgba(0,0,0,.7)", display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
            {hookLine}
          </div>
        </div>
      ) : null}

      <div style={{ position: "absolute", left: safeArea.top, bottom: safeArea.bottom, display: "flex", alignItems: "center", gap: 10, opacity: 0.85 }}>
        <div style={{ width: 20, height: 2, background: "#e8c547" }} />
        <div style={{ fontFamily: '"SF Mono", monospace', fontSize: 14, letterSpacing: 2.4, textTransform: "uppercase", color: "rgba(244,240,230,.72)" }}>
          {scene.chapterTitle || "Documentary"}
        </div>
      </div>

      {scene.caption ? (
        <div style={{ position: "absolute", left: safeArea.top, right: safeArea.top, bottom: safeArea.bottom + 34, fontFamily: FONT, fontSize: 25, lineHeight: 1.35, color: "rgba(244,240,230,.9)", maxWidth: 1280, textShadow: "0 4px 20px rgba(0,0,0,.8)" }}>
          {scene.caption}
        </div>
      ) : null}

      {scene.callouts?.length ? (
        <div style={{ position: "absolute", right: 40, bottom: 44, width: 330, borderTop: "1px solid rgba(232,197,71,.55)", paddingTop: 10 }}>
          <div style={{ fontFamily: '"SF Mono", monospace', fontSize: 10, letterSpacing: 2.4, color: "rgba(232,197,71,.9)", marginBottom: 8 }}>PLATE INDEX</div>
          {scene.callouts.map((item, i) => (
            <div key={item} style={{ display: "flex", gap: 10, alignItems: "flex-start", marginTop: 7, fontFamily: FONT, fontSize: 19, lineHeight: 1.25, color: "rgba(244,240,230,.9)" }}>
              <span style={{ fontFamily: '"SF Mono", monospace', fontSize: 10, color: "#e8c547", paddingTop: 4 }}>{String(i + 1).padStart(2, "0")}</span>
              <span>{item}</span>
            </div>
          ))}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

export const Documentary: React.FC<ReelProps> = (props) => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ backgroundColor: props.palette.bg, fontFamily: FONT, color: props.palette.text }}>
      {props.audio?.mix ? <Audio src={staticFile(props.audio.mix)} /> : null}
      {props.scenes.map((scene, index) => {
        const from = Math.round(scene.start * fps);
        const frames = Math.max(1, Math.round(scene.duration * fps));
        const previous = index ? props.scenes[index - 1] : null;
        return (
          <Sequence key={scene.id} from={from} durationInFrames={frames} premountFor={fps}>
            <DocumentaryScene
              scene={scene}
              index={index}
              isFirst={index === 0}
              isChapterStart={!previous || previous.chapter !== scene.chapter}
              hook={props.hook}
              safeArea={props.safeArea}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
