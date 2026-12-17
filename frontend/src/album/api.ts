import { enc, post, put, request } from "@/shared/api/http";
import type { Job } from "@/shared/types";
import type { AlbumState, Alternative, Edits, LiveStrip, Op } from "./types";

const base = (folder: string) => `/api/album/${enc(folder)}`;

/** Cubierta con lomo y contra, y el ancho del lomo (null: estimado por el nº de páginas). */
export type ExportOptions = { wrap: boolean; spine_mm: number | null };

export const albumApi = {
  get: (folder: string) => request<AlbumState>(base(folder)),
  build: (folder: string) => post<Job>(`${base(folder)}/build`),
  edit: (folder: string, ops: Op[]) => post<AlbumState>(`${base(folder)}/edit`, { ops }),
  putEdits: (folder: string, edits: Edits) => put<AlbumState>(`${base(folder)}/edits`, edits),
  exportPdf: (folder: string, options: ExportOptions) => post<Job>(`${base(folder)}/export`, options),
  alternatives: (folder: string, ids: string[]) =>
    post<{ alternatives: Alternative[] }>(`${base(folder)}/alternatives`, { ids }).then(
      (r) => r.alternatives,
    ),
  live: (folder: string, id: string) => request<LiveStrip>(`${base(folder)}/live/${enc(id)}`),
};
