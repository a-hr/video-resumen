import type { CSSProperties } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Segmented } from "@/shared/ui/Segmented";
import { CropEditor } from "../crop/CropEditor";
import { Inspector } from "../inspector/Inspector";
import { photosOf } from "../lib/model";
import { SpreadView } from "../spread/SpreadView";
import type { AlbumState, Selected } from "../types";
import type { EditFn } from "../useAlbum";

/** El libro, pliego a pliego. Tocar una foto o un pliego abre sus opciones a la derecha. */
export function BookView({
  state,
  busy,
  edit,
  selected,
  onSelect,
}: {
  state: AlbumState;
  busy: boolean;
  edit: EditFn;
  selected: Selected | null;
  onSelect: (s: Selected | null) => void;
}) {
  const { album } = state;
  const [columns, setColumns] = useState<"1" | "2" | "3">("1");
  const [cropping, setCropping] = useState(false);
  const list = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => e && setWidth(e.contentRect.width));
    ro.observe(list.current!);
    return () => ro.disconnect();
  }, []);
  const n = Number(columns);
  const gap = 28;
  const scale = Math.max(0.1, (width - gap * (n - 1)) / n / (2 * album.format.width_mm));

  const photo = selected?.photo ?? null;
  const spread = useMemo(() => {
    if (!selected) return null;
    const of = photo && album.spreads.find((s) => photosOf(s).some((e) => e.photo_id === photo));
    return of || album.spreads[Math.min(selected.spread, album.spreads.length - 1)];
  }, [selected, photo, album]);
  const el = (spread && photosOf(spread).find((e) => e.photo_id === photo)) || null;

  // Si lo elegido está fuera de la vista (se llega desde las fotos, o pasa a ser la portada), ir allí
  const shown = spread?.index;
  const ready = width > 0;
  useEffect(() => {
    const node = ready && shown !== undefined && document.getElementById(`pliego-${shown}`);
    if (!node) return;
    const r = node.getBoundingClientRect();
    if (r.bottom < 80 || r.top > window.innerHeight * 0.55) {
      node.scrollIntoView({ block: window.innerWidth < 1280 ? "start" : "center" });
    }
  }, [ready, shown]);

  // Con el pliego además de la foto: si la foto se quita, se sigue viendo su pliego
  const doc = useRef(album);
  useEffect(() => {
    doc.current = album;
  }, [album]);
  const onPhoto = useCallback(
    (id: string) => {
      const at = doc.current.spreads.findIndex((s) => photosOf(s).some((e) => e.photo_id === id));
      onSelect({ spread: Math.max(0, at), photo: id });
    },
    [onSelect],
  );
  const onDropPhoto = useCallback(
    (dragged: string, target: string) => {
      void edit({ op: "replace", old: target, new: dragged }).then((ok) => ok && onPhoto(dragged));
    },
    [edit, onPhoto],
  );
  const actions = useMemo(
    () => ({ selectedPhoto: photo, onPhoto, onDropPhoto }),
    [photo, onPhoto, onDropPhoto],
  );
  const names = new Map(state.chapters.map((c) => [c.id, c.name]));

  return (
    <div className={`grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px] ${spread ? "max-xl:pb-[45vh]" : ""}`}>
      <div>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="w-72">
            <Segmented
              label="Pliegos por fila"
              value={columns}
              onChange={setColumns}
              options={[
                { value: "1", label: "Grande" },
                { value: "2", label: "2 por fila" },
                { value: "3", label: "3 por fila" },
              ]}
            />
          </div>
          <p className="text-sm text-stone-500">
            Toca una foto o un pliego para editarlo. Arrastra una foto sobre otra para intercambiarlas.
          </p>
        </div>
        <div
          ref={list}
          className="grid"
          style={
            {
              gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
              gap,
              "--mm": `${scale}px`,
            } as CSSProperties
          }
        >
          {album.spreads.map((s) => {
            const pages = s.pages.filter((p) => p !== null);
            const active = spread?.index === s.index;
            return (
              <div key={s.index} id={`pliego-${s.index}`} className="scroll-mt-20">
                <div
                  role="group"
                  aria-label={`Pliego de las páginas ${pages.join(" y ")}`}
                  onClick={() => onSelect({ spread: s.index, photo: null })}
                  className={`cursor-pointer ${active ? "outline-2 outline-offset-4 outline-accent" : ""}`}
                >
                  <SpreadView spread={s} album={album} small={n === 3} actions={actions} />
                </div>
                <button
                  type="button"
                  onClick={() => onSelect({ spread: s.index, photo: null })}
                  className="mt-2 flex w-full items-baseline justify-between rounded text-xs text-stone-500 hover:text-accent"
                >
                  <span>
                    {pages.join("–")}
                    {s.locked && " · 🔒"}
                  </span>
                  <span>{s.kind === "opening" && s.chapter ? names.get(s.chapter) : ""}</span>
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* En ventanas estrechas, una hoja fija abajo: si no, quedaría al final del libro */}
      <aside
        aria-label="Edición"
        className={`scroll-thin self-start overflow-y-auto rounded-2xl bg-white p-4 ring-1 ring-stone-200 xl:sticky xl:top-4 xl:max-h-[calc(100vh-2rem)] dark:bg-stone-900 dark:ring-stone-800 ${
          spread
            ? "max-xl:fixed max-xl:inset-x-0 max-xl:bottom-0 max-xl:z-40 max-xl:max-h-[45vh] max-xl:rounded-b-none max-xl:shadow-2xl"
            : "max-xl:hidden"
        }`}
      >
        {spread && (
          <button
            type="button"
            onClick={() => onSelect(null)}
            className="sticky top-0 z-10 float-right -mt-1 ml-2 rounded-md bg-white px-2 py-1 text-sm hover:bg-stone-100 xl:hidden dark:bg-stone-900 dark:hover:bg-stone-800"
          >
            Cerrar ✕
          </button>
        )}
        {spread ? (
          <Inspector
            state={state}
            spread={spread}
            photo={el}
            busy={busy}
            edit={edit}
            onSelect={(id) => onSelect({ spread: spread.index, photo: id })}
            onCrop={() => setCropping(true)}
          />
        ) : (
          <p className="text-sm text-stone-500">
            Elige una foto o un pliego para cambiar fotos, encuadres, maqueta y textos. Nada de lo que hagas
            modifica tus fotos, y todo se puede deshacer.
          </p>
        )}
      </aside>

      {cropping && el && (
        <CropEditor
          el={el}
          saved={state.edits.crops?.[el.photo_id] ?? null}
          maxZoom={state.limits.max_zoom}
          dpiMin={state.limits.dpi_min}
          onClose={() => setCropping(false)}
          onSave={(crop) => {
            setCropping(false);
            void edit({ op: "crop", id: el.photo_id, crop });
          }}
        />
      )}
    </div>
  );
}
