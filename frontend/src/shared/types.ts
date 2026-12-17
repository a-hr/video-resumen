export type Job = {
  id: string;
  kind: "analyze" | "render" | "album" | "pdf";
  folder: string;
  status: "running" | "done" | "error";
  progress: number;
  phase: string;
  stage: string;
  detail: string;
  result: Record<string, unknown> | null;
  error: string | null;
  elapsed: number;
};

/** La carpeta de fotos de un viaje. `name` es su clave en las URL; `title`, cómo se llama el viaje. */
export type Folder = {
  name: string;
  title: string;
  photos: number;
  analyzed: boolean;
  has_album: boolean;
  videos: string[];
  job: Job | null;
};

/** Por qué se descartó una foto. */
export type Reason = { code: string; label: string; detail: string };
