import React from "react";
import {
  AbsoluteFill,
  Easing,
  Img,
  OffthreadVideo,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Captions, hexToRgba } from "./Captions";
import { FONT } from "./Reel";
import { Palette, Scene } from "./types";

const Grain: React.FC<{ opacity?: number }> = ({ opacity = 0.07 }) => (
  <svg
    style={{
      position: "absolute",
      inset: 0,
      width: "100%",
      height: "100%",
      opacity,
      mixBlendMode: "overlay",
      pointerEvents: "none",
    }}
  >
    <filter id="grain">
      <feTurbulence
        type="fractalNoise"
        baseFrequency="0.85"
        numOctaves={3}
        stitchTiles="stitch"
      />
    </filter>
    <rect width="100%" height="100%" filter="url(#grain)" />
  </svg>
);

const Vignette: React.FC<{ bg: string }> = ({ bg }) => (
  <div
    style={{
      position: "absolute",
      inset: 0,
      background: `radial-gradient(ellipse at 50% 42%, transparent 30%, ${hexToRgba(
        bg,
        0.28,
      )} 72%, ${hexToRgba(bg, 0.82)} 100%)`,
      pointerEvents: "none",
    }}
  />
);

export const SceneView: React.FC<{
  scene: Scene;
  palette: Palette;
  safeArea: { top: number; bottom: number };
  hook: string;
  loopImage?: string | null;
  captionMode?: string;
  isFirst: boolean;
  isLast: boolean;
}> = ({ scene, palette, safeArea, hook, loopImage, captionMode = "clean", isFirst, isLast }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const cutFrame = scene.imageB ? Math.round(durationInFrames * 0.52) : durationInFrames;
  const showB = Boolean(scene.imageB) && frame >= cutFrame;
  const localFrame = showB ? frame - cutFrame : frame;
  const localDuration = showB ? Math.max(1, durationInFrames - cutFrame) : Math.max(1, cutFrame);
  const progress = Math.min(1, localFrame / Math.max(1, localDuration - 1));

  const move = (scene.cameraMove ?? "").toLowerCase();
  const zoomIn = move === "push_in"
    ? true
    : move === "pull_out"
      ? false
      : (scene.index + (showB ? 1 : 0)) % 2 === 0;
  const scale = interpolate(
    progress,
    [0, 1],
    zoomIn ? [1.035, 1.135] : [1.135, 1.035],
    { easing: Easing.bezier(0.22, 0.1, 0.28, 1) },
  );
  const pan = interpolate(progress, [0, 1], scene.index % 2 ? [-22, 22] : [22, -22]);
  const drift = interpolate(progress, [0, 1], [8, -8]);

  // A small, deliberate punch-in at mid-scene adds a new visual event without
  // generating another still. Keep it subtle; the cut is the main interrupt.
  const interrupt = (scene.patternInterrupt ?? "none").toLowerCase();
  const midpoint = durationInFrames * 0.52;
  const punch = interrupt === "punch_in"
    ? interpolate(
        frame,
        [midpoint - 5, midpoint, midpoint + 7],
        [1, 1.045, 1],
        { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
      )
    : 1;

  let opacity = 1;
  let clipPath: string | undefined;
  let entrance = 1;
  if (scene.transition === "fade") {
    opacity = interpolate(
      frame,
      [0, 7, Math.max(8, durationInFrames - 6), durationInFrames],
      [0, 1, 1, 0],
      { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
    );
  } else if (scene.transition === "wipe") {
    const p = interpolate(frame, [0, 11], [100, 0], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.bezier(0.75, 0, 0.2, 1),
    });
    clipPath = `inset(0 ${p}% 0 0)`;
  } else if (scene.transition === "zoom") {
    entrance = interpolate(frame, [0, 13], [1.14, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.bezier(0.16, 1, 0.3, 1),
    });
  }

  const loopStart = Math.max(0, durationInFrames - Math.round(fps * 1.15));
  const loopOpacity = isLast && loopImage
    ? interpolate(frame, [loopStart, loopStart + Math.round(fps * 0.35), durationInFrames - 1],
        [0, 1, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : 0;

  const hookOpacity = interpolate(
    frame,
    [0, 5, Math.round(2.4 * fps), Math.round(3.0 * fps)],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const hookRise = interpolate(frame, [0, 12], [18, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });

  // The loop card must survive the last scene's fade-out. Without this the
  // final frames fade to black even though the loop image is fully opaque.
  const rootOpacity = isLast && loopImage && loopOpacity > 0
    ? Math.max(opacity, loopOpacity)
    : opacity;

  return (
    <AbsoluteFill
      style={{
        opacity: rootOpacity,
        clipPath,
        backgroundColor: palette.bg,
      }}
    >
      <AbsoluteFill style={{ transform: `scale(${scale * entrance * punch})` }}>
        {scene.clip ? (
          <OffthreadVideo
            muted
            src={staticFile(scene.clip)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `translate(${pan}px, ${drift}px) scale(1.04)`,
            }}
          />
        ) : scene.imageB && showB ? (
          <Img
            src={staticFile(scene.imageB)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `translate(${pan}px, ${drift}px)`,
            }}
          />
        ) : scene.image ? (
          <Img
            src={staticFile(scene.image)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `translate(${pan}px, ${drift}px)`,
            }}
          />
        ) : (
          <div
            style={{
              width: "100%",
              height: "100%",
              background: `linear-gradient(160deg, ${palette.panel}, ${palette.bg})`,
            }}
          />
        )}
      </AbsoluteFill>

      {/* Brand bloom */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(680px 680px at 88% 6%, ${hexToRgba(
            palette.accent,
            0.22,
          )}, transparent 70%)`,
          mixBlendMode: "screen",
          pointerEvents: "none",
        }}
      />

      {/* Legibility gradients */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `linear-gradient(180deg, ${hexToRgba(
            palette.bg,
            0.72,
          )} 0%, transparent 22%, transparent 44%, ${hexToRgba(
            palette.bg,
            0.86,
          )} 78%, ${hexToRgba(palette.bg, 0.97)} 100%)`,
          pointerEvents: "none",
        }}
      />
      <Vignette bg={palette.bg} />
      <Grain />

      {/* Hook title */}
      {isFirst ? (
        <div
          style={{
            position: "absolute",
            top: safeArea.top + 118,
            left: 64,
            right: 64,
            opacity: hookOpacity,
            transform: `translateY(${hookRise}px)`,
          }}
        >
          <div
            style={{
              width: 64,
              height: 6,
              backgroundColor: palette.accent,
              marginBottom: 26,
            }}
          />
          <div
            style={{
              fontFamily: FONT,
              fontSize: 92,
              fontWeight: 900,
              lineHeight: 0.98,
              letterSpacing: -3,
              textTransform: "uppercase",
              color: palette.text,
              textShadow: "0 10px 44px rgba(0,0,0,0.65)",
              maxWidth: 900,
            }}
          >
            {hook}
          </div>
        </div>
      ) : null}

      <div
        style={{
          opacity: isLast && loopImage
            ? interpolate(frame, [loopStart - 8, loopStart], [1, 0], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              })
            : 1,
        }}
      >
        <Captions
          words={scene.words}
          caption={scene.caption}
          palette={palette}
          safeArea={safeArea}
          beat={scene.beat}
          sceneStart={scene.start}
          mode={captionMode}
        />
      </div>

      {/* Loop card: a pixel-matched snapshot of frame 0, captured after the first
          render pass. No gradient, no CTA — the cut must restart seamlessly. */}
      {loopOpacity > 0 && loopImage ? (
        <AbsoluteFill style={{ opacity: loopOpacity }}>
          <Img
            src={staticFile(loopImage)}
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
