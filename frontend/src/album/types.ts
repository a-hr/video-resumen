import type { Reason } from "@/shared/types";

export type Rect = [number, number, number, number];
export type Quad = [[number, number], [number, number], [number, number], [number, number]]; // ↖ ↗ ↘ ↙
export type Role = "cover" | "hero" | "closer" | "body";

export type AlbumItem = {
  id: string;
  role: Role | null; // papel en el libro; null = no está
  chosen: boolean;
  chapter: number | null;
  scene: string | null;
  reason: Reason | null; // por qué no se eligió sola
  score: number;
  kind: "photo" | "live";
  taken_at: string;
  width: number;
  height: number;
  thumb: string;
  image: string;
};

/** Un fotograma de una secuencia, dentro del marco de su foto. */
export type LiveFrame = { t: number; rect: Rect; image: PhotoEl["image"]; crop: Rect; dpi: number };

export type PhotoEl = {
  type: "photo";
  id: string;
  pages: number[];
  rect: Rect;
  photo_id: string;
  image: { work: string; thumb: string; width: number; height: number };
  crop: Rect;
  quad?: Quad | null; // encuadre girado: esquinas del marco sobre la foto; manda sobre `crop`
  fit: "cover" | "contain";
  role: Role;
  scene: string | null;
  dpi: number;
  kept: number;
  crop_manual: boolean;
  live_t: number | null; // la imagen es este instante de la Live Photo
  frames: LiveFrame[]; // secuencia: se dibujan estos en vez de `image`
  warnings: string[];
};

export type TextEl = {
  type: "text";
  id: string;
  pages: number[];
  rect: Rect;
  text: string;
  style: string;
  font: string;
  weight: number | null;
  size_pt: number;
  line_height: number;
  tracking: number;
  align: "left" | "center" | "right";
  valign: "top" | "middle" | "bottom";
  color: string;
};

export type MapEl = {
  type: "map";
  id: string;
  pages: number[];
  rect: Rect;
  polylines: [number, number][][];
  points: { x: number; y: number; r: number; emphasis: boolean }[];
  labels: {
    x: number;
    y: number;
    text: string;
    anchor: "start" | "middle" | "end";
    size_pt: number;
    font: string;
    weight: number | null;
    color: string | null;
  }[];
  stroke: string;
  stroke_mm: number;
  dash_mm: [number, number] | null;
  fill: string;
  base: { rect: Rect; svg: string; ground: string } | null; // plano de la ciudad, detrás de todo
  halo_mm: number;
  land: [number, number][][];
  land_fill: string;
  land_stroke: string;
  land_stroke_mm: number;
};

export type EditableText = {
  key: string;
  kind: "title" | "dates" | "chapter" | "scene" | "caption";
  page: number;
  value: string;
  auto: string;
};

export type Spread = {
  index: number;
  kind: "title" | "front" | "opening" | "body" | "closing";
  pages: [number | null, number | null];
  chapter: string | null;
  templates: (string | null)[];
  locked: boolean;
  texts: EditableText[];
  elements: (PhotoEl | TextEl | MapEl)[];
};

export type AlbumDoc = {
  title: string;
  dates: string | null;
  pages: number;
  format: { width_mm: number; height_mm: number; bleed_mm: number; dpi_min: number; dpi_target: number };
  style: {
    paper: string;
    ink: string;
    muted: string;
    fonts: { key: string; url: string; variable: boolean }[];
  };
  spreads: Spread[];
  stats: { photos: number };
  warnings: string[];
};

/** Documento de ediciones: la web solo lo guarda y lo devuelve (deshacer), y lee los encuadres. */
export type Edits = Record<string, unknown> & { crops?: Record<string, Crop> };

/** Lo que se está editando en la maqueta: un pliego o una de sus fotos. */
export type Selected = { spread: number; photo: string | null };

export type SceneInfo = {
  key: string;
  id: string;
  name: string;
  auto_name: string | null;
  generic: boolean;
  label: string;
};
export type ChapterInfo = {
  key: string;
  id: string;
  name: string;
  auto_name: string | null;
  dates: string;
  scenes: SceneInfo[];
};

export type PrintState = {
  fresh: boolean; // false: el álbum ha cambiado desde que se hizo
  spine_mm: number | null;
  checks: { level: "error" | "warning" | "ok"; message: string }[];
  files: {
    kind: "interior" | "cubierta";
    name: string;
    url: string;
    bytes: number;
    size_mm: [number, number];
  }[];
};

export type AlbumState = {
  folder: string;
  manual: boolean;
  edited: boolean;
  edits: Edits;
  frames: Record<string, number[]>; // Live Photos: [t] = ese fotograma; cuatro = secuencia
  style: string;
  styles: { id: string; label: string; hint: string }[];
  chapters: ChapterInfo[];
  items: AlbumItem[];
  album: AlbumDoc;
  pdf: PrintState | null;
  limits: { min_pages: number; max_pages: number; max_zoom: number; max_photos: number; dpi_min: number };
};

/** Encuadre a mano: centro, zoom y giros en grados (ver `lib/framing.ts`). */
export type Crop = {
  x: number;
  y: number;
  zoom: number;
  angle: number;
  yaw: number; // sobre el eje vertical
  pitch: number; // sobre el horizontal
  flip_x: boolean;
  flip_y: boolean;
};

/** Fotogramas entre los que elegir y los cuatro que se proponen como secuencia. */
export type LiveStrip = { frames: { t: number; url: string }[]; sequence: number[] };
export type SpreadLayout = { templates: string[]; pages: string[][] };
export type Alternative = SpreadLayout & { cost: number; photos: PhotoEl[] };

export type Op =
  | { op: "include"; ids: string[]; value: boolean }
  | { op: "remove"; id: string }
  | { op: "replace"; old: string; new: string }
  | { op: "role"; role: "cover" | "closer" | "hero"; id: string }
  | { op: "text"; key: string; value: string | null }
  | { op: "crop"; id: string; crop: Crop | null }
  | { op: "template"; id: string; template: string | null }
  | { op: "pages"; value: number | null }
  | { op: "lock"; spread: number; value: boolean }
  | { op: "arrange"; spread: number; layout: SpreadLayout }
  | { op: "add"; spread: number; id: string }
  | { op: "relayout" }
  | { op: "frames"; id: string; times: number[] | null }
  | { op: "style"; value: string }
  | { op: "reset"; what: "all" | "selection" };
