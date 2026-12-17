import { useState } from "react";
import { REDO_KEYS, UNDO_KEYS } from "@/shared/lib/platform";
import type { Folder } from "@/shared/types";
import { Button } from "@/shared/ui/Button";
import { EmptyCard } from "@/shared/ui/EmptyCard";
import { JobProgress } from "@/shared/ui/JobProgress";
import { Notice } from "@/shared/ui/Notice";
import { Segmented } from "@/shared/ui/Segmented";
import { Spinner } from "@/shared/ui/Spinner";
import { BookView } from "./book/BookView";
import { ExportDialog } from "./export/ExportDialog";
import { PageStepper } from "./PageStepper";
import { PhotosView } from "./photos/PhotosView";
import { AlbumFonts } from "./spread/AlbumFonts";
import type { AlbumState, Selected } from "./types";
import type { AlbumHandle } from "./useAlbum";
import { useAlbum } from "./useAlbum";
import { useUndoKeys } from "./useUndoKeys";

type View = "photos" | "book";

/** Página «Álbum» de una carpeta: crearlo y, cuando lo hay, elegir fotos y editar la maqueta. */
export function AlbumPage({
  folder,
  onChanged,
  onError,
}: {
  folder: Folder;
  onChanged: () => void;
  onError: (msg: string) => void;
}) {
  const album = useAlbum(folder, { onChanged, onError });
  const { state, job } = album;

  if (job && job.status !== "done") {
    return (
      <>
        <JobProgress job={job} label="Creando el álbum" />
        {job.status === "error" && (
          <Button className="mt-4" onClick={() => void album.build()}>
            Volver a intentarlo
          </Button>
        )}
      </>
    );
  }
  if (state) return <AlbumEditor album={album} state={state} />;
  if (album.missing) {
    return (
      <EmptyCard
        title="Esta carpeta aún no tiene álbum"
        action={<Button onClick={() => void album.build()}>Crear álbum</Button>}
      >
        Se eligen las mejores fotos, se ordenan por ciudades y barrios y se maqueta un libro de 30 × 30 cm.
        Después puedes cambiar las fotos, los encuadres, la composición y los textos.
        {!folder.analyzed &&
          " La primera vez hay que analizar las fotos: unos minutos con una carpeta grande."}
      </EmptyCard>
    );
  }
  if (album.loadError) {
    return (
      <div role="alert">
        <EmptyCard
          title="No se ha podido abrir el álbum"
          action={<Button onClick={() => void album.load()}>Reintentar</Button>}
        >
          {album.loadError}
        </EmptyCard>
      </div>
    );
  }
  return <Spinner />;
}

function AlbumEditor({ album, state }: { album: AlbumHandle; state: AlbumState }) {
  const { busy, undo, redo, edit, exportJob } = album;
  const [view, setView] = useState<View>("photos");
  const [selected, setSelected] = useState<Selected | null>(null);
  const [exporting, setExporting] = useState(false);
  useUndoKeys(undo, redo);

  const { album: book, limits } = state;
  const chapters = new Set(book.spreads.map((s) => s.chapter).filter(Boolean)).size;
  return (
    <div>
      <AlbumFonts album={book} />
      <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-3">
        <div className="mr-auto">
          <h2 className="text-2xl font-semibold tracking-tight">{book.title}</h2>
          <p className="text-sm text-stone-500">
            {book.stats.photos} fotos de {state.items.length} · {chapters}{" "}
            {chapters === 1 ? "capítulo" : "capítulos"}
            {book.dates && ` · ${book.dates}`}
          </p>
        </div>
        <span className="w-4" aria-live="polite">
          {busy && <Spinner className="text-accent" />}
        </span>
        <PageStepper
          pages={book.pages}
          min={limits.min_pages}
          max={limits.max_pages}
          busy={busy}
          onChange={(value) => edit({ op: "pages", value })}
        />
        <div className="flex gap-1">
          <Button
            variant="secondary"
            disabled={!undo}
            onClick={() => undo?.()}
            title={`Deshacer (${UNDO_KEYS})`}
          >
            ↶ Deshacer
          </Button>
          <Button
            variant="secondary"
            disabled={!redo}
            onClick={() => redo?.()}
            title={`Rehacer (${REDO_KEYS})`}
            aria-label="Rehacer"
          >
            ↷
          </Button>
        </div>
        <Button onClick={() => setExporting(true)}>
          {exportJob?.status === "running"
            ? `Creando PDF · ${Math.round(exportJob.progress * 100)} %`
            : "Exportar PDF"}
        </Button>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="w-64">
          <Segmented<View>
            label="Vista del álbum"
            value={view}
            onChange={setView}
            options={[
              { value: "photos", label: "Elegir fotos" },
              { value: "book", label: "Maqueta" },
            ]}
          />
        </div>
        <div className="w-52" title={state.styles.find((s) => s.id === state.style)?.hint}>
          <Segmented<string>
            label="Estilo del álbum"
            value={state.style}
            onChange={(value) => void edit({ op: "style", value })}
            options={state.styles.map((s) => ({ value: s.id, label: s.label }))}
          />
        </div>
        <span className="text-sm text-stone-500">
          {state.manual ? "Selección a tu gusto" : "Selección automática: toca una foto para cambiarla"}
        </span>
        <div className="ml-auto flex gap-1">
          {state.manual && (
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => void edit({ op: "relayout" })}
              title="Vuelve a repartir las mismas fotos en los pliegos que no estén fijados"
            >
              Recolocar el libro
            </Button>
          )}
          {state.edited && (
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => void edit({ op: "reset", what: "all" })}
              title="Quita todos tus cambios (se puede deshacer)"
            >
              Empezar de cero
            </Button>
          )}
        </div>
      </div>

      {book.warnings.length > 0 && (
        <Notice tone="warning" className="mb-4">
          <details>
            <summary className="cursor-pointer">
              ⚠ {book.warnings[0]}
              {book.warnings.length > 1 && ` (y ${book.warnings.length - 1} más)`}
            </summary>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {book.warnings.slice(1).map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </details>
        </Notice>
      )}

      {exporting && (
        <ExportDialog
          folder={state.folder}
          pdf={state.pdf}
          job={exportJob}
          onExport={(options) => void album.exportPdf(options)}
          onClose={() => setExporting(false)}
        />
      )}

      {view === "photos" ? (
        <PhotosView
          state={state}
          edit={edit}
          onSeeInBook={(id) => {
            setSelected({ spread: 0, photo: id });
            setView("book");
          }}
        />
      ) : (
        <BookView state={state} busy={busy} edit={edit} selected={selected} onSelect={setSelected} />
      )}
    </div>
  );
}
