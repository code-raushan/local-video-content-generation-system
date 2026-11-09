import { Composition } from "remotion";
import { Reel } from "./Reel";
import { Documentary } from "./Documentary";
import { defaultProps, ReelProps } from "./types";

export const RemotionRoot: React.FC = () => {
  return (
    <>
    <Composition
      id="Documentary"
      component={Documentary}
      durationInFrames={180}
      fps={30}
      width={1920}
      height={1080}
      defaultProps={{ ...defaultProps, width: 1920, height: 1080, mode: "longform" }}
      calculateMetadata={({ props }) => {
        const p = props as ReelProps;
        const fps = p.fps || 30;
        return {
          durationInFrames: Math.max(1, Math.round((p.duration || 6) * fps)),
          fps,
          width: p.width || 1920,
          height: p.height || 1080,
        };
      }}
    />
    <Composition
      id="Reel"
      component={Reel}
      durationInFrames={180}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={defaultProps}
      calculateMetadata={({ props }) => {
        const p = props as ReelProps;
        const fps = p.fps || 30;
        return {
          durationInFrames: Math.max(1, Math.round((p.duration || 6) * fps)),
          fps,
          width: p.width || 1080,
          height: p.height || 1920,
        };
      }}
    />
    </>
  );
};
