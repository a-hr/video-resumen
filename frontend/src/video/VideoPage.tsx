import type { Folder } from "@/shared/types";
import { Button } from "@/shared/ui/Button";
import { EmptyCard } from "@/shared/ui/EmptyCard";
import { JobProgress } from "@/shared/ui/JobProgress";
import { Notice } from "@/shared/ui/Notice";
import { Spinner } from "@/shared/ui/Spinner";
import { videoApi } from "./api";
import { PhotoGrid } from "./photos/PhotoGrid";
import { TimelineView } from "./timeline/TimelineView";
import type { VideoProject } from "./useVideoProject";

/** Página «Vídeo» de una carpeta: las fotos elegidas, descartadas y candidatas. */
export function VideoPage({ folder, project }: { folder: Folder; project: VideoProject }) {
  const { selection, analyzeJob } = project;
  const analyzing = analyzeJob?.status === "running";
  return (
    <main className="min-w-0">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">{folder.name}</h2>
          <p className="text-sm text-stone-500">
            {folder.photos} fotos
            {selection &&
              ` · ${selection.stats.candidates} válidas · ${selection.stats.selected} en el vídeo · ${selection.stats.dup_groups} grupos de duplicados`}
          </p>
        </div>
        {selection && (
          <Button variant="secondary" onClick={() => void project.analyze()} disabled={analyzing}>
            {analyzing ? <Spinner /> : "↻"} Volver a analizar
          </Button>
        )}
      </div>

      {analyzeJob && analyzeJob.status !== "done" && (
        <div className="mb-4">
          <JobProgress job={analyzeJob} label="Analizando las fotos" />
        </div>
      )}

      {selection ? (
        <>
          {selection.warning && (
            <Notice tone="warning" className="mb-3">
              ⚠ {selection.warning}. Los planos se alargan para cubrir la duración.
            </Notice>
          )}
          <PhotoGrid
            selection={selection}
            busyId={project.busyId}
            onOverride={(id, state) => void project.override(id, state)}
          />
          <TimelineDetails project={project} />
          <VideoLinks folder={folder} />
        </>
      ) : (
        !analyzing && <NoSelection project={project} />
      )}
    </main>
  );
}

function NoSelection({ project }: { project: VideoProject }) {
  if (project.status === "missing") {
    return (
      <EmptyCard
        title="Esta carpeta aún no está analizada"
        action={<Button onClick={() => void project.analyze()}>Analizar carpeta</Button>}
      >
        Se eligen las mejores fotos, se descartan las borrosas, capturas y duplicados. La primera vez tarda
        unos segundos por cada 100 fotos; después va de caché.
      </EmptyCard>
    );
  }
  if (project.status === "error") {
    return (
      <EmptyCard
        title="No se han podido cargar las fotos"
        action={<Button onClick={project.reload}>Reintentar</Button>}
      />
    );
  }
  return <Spinner />;
}

function TimelineDetails({ project }: { project: VideoProject }) {
  return (
    <details
      className="mt-8 rounded-2xl bg-stone-100/70 p-4 dark:bg-stone-900/60"
      open={project.timelineOpen}
      onToggle={(e) => project.setTimelineOpen(e.currentTarget.open)}
    >
      <summary className="cursor-pointer text-sm font-medium select-none">
        Timeline (depuración): forma de onda, beats y planos
      </summary>
      <div className="mt-3">
        {!project.summary ? (
          <p className="text-sm text-stone-500">Elige una canción para ver el timeline.</p>
        ) : project.timeline ? (
          <TimelineView data={project.timeline} />
        ) : (
          <Spinner />
        )}
      </div>
    </details>
  );
}

function VideoLinks({ folder }: { folder: Folder }) {
  if (!folder.videos.length) return null;
  return (
    <p className="mt-4 text-xs text-stone-500">
      Vídeos generados:{" "}
      {folder.videos.map((v, i) => (
        <span key={v}>
          {i > 0 && " · "}
          <a
            className="text-accent hover:underline"
            href={videoApi.videoUrl(folder.name, v)}
            target="_blank"
            rel="noreferrer"
          >
            {v}
          </a>
        </span>
      ))}
    </p>
  );
}
