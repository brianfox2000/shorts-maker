import React from "react";
import {
  AbsoluteFill,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { loadFont } from "@remotion/google-fonts/Inter";

const { fontFamily } = loadFont("normal", { weights: ["800"], subsets: ["latin"] });

type Word = { text: string; highlight: boolean };
type CaptionLine = { from: number; durationInFrames: number; words: Word[] };
export type ShortProps = {
  video: string;
  captions: CaptionLine[];
  highlightColor: string;
  durationInFrames: number;
};

// Each word springs up a beat after the one before it.
const Caption: React.FC<{ line: CaptionLine; color: string }> = ({ line, color }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "6px 18px", maxWidth: 940 }}>
      {line.words.map((word, i) => {
        const enter = spring({
          frame: frame - i * 3,
          fps,
          config: { damping: 16, stiffness: 140, mass: 0.7 },
        });
        return (
          <span
            key={i}
            style={{
              fontFamily,
              fontWeight: 800,
              fontSize: 74,
              lineHeight: 1.08,
              letterSpacing: -1,
              color: word.highlight ? color : "#ffffff",
              opacity: enter,
              transform: `translateY(${interpolate(enter, [0, 1], [34, 0])}px)`,
              textShadow: "0 2px 14px rgba(0,0,0,0.6)",
            }}
          >
            {word.text}
          </span>
        );
      })}
    </div>
  );
};

export const Short: React.FC<ShortProps> = ({ video, captions, highlightColor }) => (
  <AbsoluteFill style={{ backgroundColor: "black" }}>
    {video ? (
      <OffthreadVideo src={staticFile(video)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
    ) : null}
    {captions.length > 0 ? (
      // A soft shadow at the bottom keeps white text readable on bright video.
      <AbsoluteFill
        style={{ background: "linear-gradient(to top, rgba(0,0,0,0.8) 0%, rgba(0,0,0,0.5) 22%, rgba(0,0,0,0) 42%)" }}
      />
    ) : null}
    {captions.map((line, i) => (
      <Sequence key={i} from={line.from} durationInFrames={line.durationInFrames}>
        <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center", paddingBottom: 360 }}>
          <Caption line={line} color={highlightColor} />
        </AbsoluteFill>
      </Sequence>
    ))}
  </AbsoluteFill>
);
