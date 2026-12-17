import type { Job } from "@/shared/types";
import { videoApi } from "../api";

type Result = { filename: string; size: number };

/** El vídeo recién hecho, para verlo y descargarlo. */
export function RenderResult({ folder, job, wide }: { folder: string; job: Job; wide: boolean }) {
  const { filename, size } = job.result as Result;
  const url = videoApi.videoUrl(folder, filename);
  return (
    <div className="space-y-2">
      <video
        key={job.id}
        src={url}
        controls
        playsInline
        className={`mx-auto rounded-xl bg-black ${wide ? "w-full" : "max-h-[70vh]"}`}
      />
      <div className="flex items-center justify-between text-xs text-stone-500">
        <span>
          {filename} · {(size / 1e6).toFixed(1)} MB · hecho en {job.elapsed.toFixed(0)} s
        </span>
        <a href={`${url}?download=true`} className="font-medium text-accent hover:underline" download>
          Descargar
        </a>
      </div>
    </div>
  );
}
