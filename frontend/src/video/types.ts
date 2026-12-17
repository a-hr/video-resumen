import type { Reason } from "@/shared/types";

export type Score = {
  total: number;
  aesthetic: number;
  technical: number;
  people: number;
  motion: number;
  faces: number;
};

export type Override = "pinned" | "excluded" | null;

export type Item = {
  id: string;
  status: "selected" | "candidate" | "discarded";
  position: number | null;
  role: "opener" | "closer" | "body" | null;
  moment: number | null;
  override: Override;
  reasons: Reason[];
  score: Score;
  dup_group: number | null;
  kind: "photo" | "live";
  taken_at: string;
  undated: boolean; // sin fecha EXIF fiable: `taken_at` no es cuándo se hizo
  place: string | null;
  width: number | null;
  height: number | null;
  faces: number;
  thumb: string;
  image: string;
};

export type Moment = { id: number; label: string; n_candidates: number; quota: number };
export type DupGroup = { id: number; members: string[]; kept: string | null };

export type Selection = {
  folder: string;
  warning: string | null;
  selected: string[];
  opener: string | null;
  closer: string | null;
  moments: Moment[];
  dup_groups: DupGroup[];
  stats: {
    photos: number;
    candidates: number;
    selected: number;
    dup_groups: number;
    discarded_by: Record<string, number>;
  };
  items: Item[];
};

export type Track = {
  id: string;
  title: string;
  duration: number;
  origin: string;
  tempo?: number;
  intro_end?: number;
};

export type Library = { local: Track[]; uploads: Track[] };

/** Qué duraciones, formatos y plantillas hay lo dice `AppConfig`. */
export type Settings = {
  music: string | null;
  duration: string;
  template: string;
  format: string;
  title: string;
  subtitle: string;
  name: string;
  outro: string;
};

export type TimelineSummary = {
  duration: number;
  shots: number;
  tempo: number;
  start: number;
  song: string;
  notes: string[];
  template: string;
  format: string;
  live: number;
  crossfades: number;
};

export type AppConfig = {
  templates: { id: string; label: string; title: string | null; outro: string | null }[];
  formats: string[];
  durations: string[];
  dev_local_music: boolean;
  max_upload_mb: number;
  min_duration_s: number;
};

export type Shot = {
  index: number;
  photo_id: string;
  role: string;
  start: number;
  end: number;
  start_frame: number;
  end_frame: number;
  beats: number;
  energy: number;
  fit: "cover" | "blur_pad";
  media: { type: "image" | "video"; clip_in?: number | null; clip_out?: number | null; speed: number };
  transition_in: { type: "cut" | "crossfade"; duration: number };
};

export type TimelineData = {
  timeline: {
    duration: number;
    frames: number;
    format: { name: string; width: number; height: number; fps: number };
    audio: { title: string; start: number; tempo: number };
    beats: number[];
    downbeats: number[];
    energy_hz: number;
    energy: number[];
    shots: Shot[];
    texts: { kind: "title" | "outro"; text: string; subtitle?: string | null; start: number; end: number }[];
    notes: string[];
  };
  thumbs: Record<string, string>;
  song: {
    duration: number;
    energy_hz: number;
    energy: number[];
    wave_hz: number;
    wave: [number, number][];
    intro_end: number;
  };
};
