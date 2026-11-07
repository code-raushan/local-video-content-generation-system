import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { SceneView } from "./Scene";
import { ReelProps } from "./types";

export const FONT =
  '"Helvetica Neue", "SF Pro Display", "Inter", Helvetica, Arial, sans-serif';

const ProgressBar: React.FC<{ accent: string }> = ({ accent }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const pct = Math.min(1, frame / Math.max(1, durationInFrames - 1));
  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        right: 0,
        height: 6,
        backgroundColor: "rgba(255,255,255,0.10)",
        zIndex: 50,
      }}
    >
      <div
        style={{
          height: "100%",
          width: `${pct * 100}%`,
          backgroundColor: accent,
        }}
      />
    </div>
  );
};

export const Reel: React.FC<ReelProps> = (props) => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill
      style={{
        backgroundColor: props.palette.bg,
        fontFamily: FONT,
        color: props.palette.text,
      }}
    >
      {props.audio?.mix ? <Audio src={staticFile(props.audio.mix)} /> : null}

      {props.scenes.map((scene) => {
        const from = Math.round(scene.start * fps);
        const frames = Math.max(1, Math.round(scene.duration * fps));
        return (
          <Sequence
            key={scene.id}
            from={from}
            durationInFrames={frames}
            premountFor={fps}
          >
            <SceneView
              scene={scene}
              palette={props.palette}
              safeArea={props.safeArea}
              hook={props.hook}
              loopImage={props.loopImage ?? null}
              captionMode={props.captionMode ?? "clean"}
              isFirst={scene.index === 0}
              isLast={scene.index === props.scenes.length - 1}
            />
          </Sequence>
        );
      })}

      {props.captionMode !== "clean" ? <ProgressBar accent={props.palette.accent} /> : null}
    </AbsoluteFill>
  );
};
