import { enc, errorFrom, post, request, unreachable } from "@/shared/api/http";
import type { Job } from "@/shared/types";
import type {
  AppConfig,
  Library,
  Override,
  Selection,
  Settings,
  TimelineData,
  TimelineSummary,
  Track,
} from "./types";

const base = (folder: string) => `/api/folders/${enc(folder)}`;

export const videoApi = {
  config: () => request<AppConfig>("/api/config"),
  analyze: (folder: string) => post<Job>(`${base(folder)}/analyze`),
  selection: (folder: string) => request<Selection>(`${base(folder)}/selection`),
  override: (folder: string, id: string, state: Override, settings: Settings) =>
    post<{ selection: Selection; timeline: TimelineSummary | null }>(`${base(folder)}/overrides`, {
      id,
      state,
      settings: settings.music ? settings : null,
    }),
  timeline: (folder: string, settings: Settings) =>
    post<{ selection: Selection; timeline: TimelineSummary }>(`${base(folder)}/timeline`, settings),
  timelineData: (folder: string) => request<TimelineData>(`${base(folder)}/timeline`),
  render: (folder: string, settings: Settings) => post<Job>(`${base(folder)}/render`, settings),
  videoUrl: (folder: string, file: string) => `${base(folder)}/videos/${enc(file)}`,
  music: () => request<Library>("/api/music"),
  musicInfo: (id: string) => request<Track>(`/api/music/info?id=${enc(id)}`),
  audioUrl: (id: string) => `/api/music/audio?id=${enc(id)}`,
};

/** Sube una canción con progreso (fetch no informa del avance de subida; XHR sí). */
export function uploadSong(file: File, onProgress: (frac: number) => void): Promise<Track> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/music/upload");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve(JSON.parse(xhr.responseText) as Track);
      else reject(errorFrom(xhr.status, xhr.responseText));
    };
    xhr.onerror = () => reject(unreachable());
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}
