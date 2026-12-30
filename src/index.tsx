import React from "react";
import { Composition, registerRoot } from "remotion";
import { Short, type ShortProps } from "./Short";

const defaults: ShortProps = {
  video: "",
  captions: [],
  highlightColor: "#fbbf24",
  durationInFrames: 90,
};

const Root: React.FC = () => (
  <Composition
    id="Short"
    component={Short}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={defaults.durationInFrames}
    defaultProps={defaults}
    calculateMetadata={({ props }) => ({ durationInFrames: props.durationInFrames })}
  />
);

registerRoot(Root);
