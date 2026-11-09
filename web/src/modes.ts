import { Channel, Project } from "./api";

export type ContentMode = "shorts" | "longform";

export function channelMode(channel?: Channel | null): ContentMode {
  return (channel?.content as { mode?: string } | undefined)?.mode === "longform"
    ? "longform"
    : "shorts";
}

export function modeLabel(mode: ContentMode | string | undefined): string {
  return mode === "longform" ? "Long-form" : "Reels / Shorts";
}

export function modeShort(mode: ContentMode | string | undefined): string {
  return mode === "longform" ? "Long" : "Reels";
}

export function projectMode(project: Project, channels: Channel[]): ContentMode {
  if (project.mode === "longform" || project.mode === "shorts") return project.mode;
  return channelMode(channels.find((channel) => channel.slug === project.channel));
}
