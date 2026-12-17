import type { Folder } from "@/shared/types";

export function FolderList({
  folders,
  current,
  album = false,
  onSelect,
}: {
  folders: Folder[];
  current: string | null;
  album?: boolean; // en la página del álbum, la etiqueta dice si ya lo tiene
  onSelect: (name: string) => void;
}) {
  return (
    <nav aria-label="Viajes" className="space-y-1.5">
      {folders.map((f) => (
        <button
          key={f.name}
          type="button"
          onClick={() => onSelect(f.name)}
          aria-current={current === f.name}
          className={`w-full rounded-xl px-3.5 py-3 text-left transition ${
            current === f.name
              ? "bg-white shadow-sm ring-1 ring-stone-300 dark:bg-stone-900 dark:ring-stone-700"
              : "hover:bg-stone-200/60 dark:hover:bg-stone-900"
          }`}
        >
          <div className="font-medium break-words">{f.title}</div>
          <div className="mt-1 flex items-center justify-between gap-2">
            <span className="text-xs text-stone-500 dark:text-stone-400">
              {f.photos} fotos
              {!album &&
                f.videos.length > 0 &&
                ` · ${f.videos.length} vídeo${f.videos.length > 1 ? "s" : ""}`}
            </span>
            {f.job ? (
              <span className="text-xs text-accent">{Math.round(f.job.progress * 100)}%</span>
            ) : (album ? f.has_album : f.analyzed) ? (
              <span className="flex-none rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300">
                {album ? "Con álbum" : "Analizado"}
              </span>
            ) : (
              <span className="flex-none rounded-full bg-stone-200 px-2 py-0.5 text-[11px] text-stone-600 dark:bg-stone-800 dark:text-stone-400">
                {album ? "Sin álbum" : "Sin analizar"}
              </span>
            )}
          </div>
        </button>
      ))}
    </nav>
  );
}
