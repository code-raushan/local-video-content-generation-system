import { Composition } from "remotion";
import { Reel } from "./Reel";
import { defaultProps, ReelProps } from "./types";

export const RemotionRoot: React.FC = () => {
  return (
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
  );
};
