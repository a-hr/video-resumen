import { useCallback, useMemo, useState } from "react";
import { clamp } from "@/shared/lib/math";
import { Segmented } from "@/shared/ui/Segmented";
import { InlineText } from "../components/InlineText";
import type { AlbumItem, AlbumState } from "../types";
import type { EditFn } from "../useAlbum";
import { Lightbox } from "./Lightbox";
import { PhotoTile } from "./PhotoTile";
import { usePendingToggles } from "./usePendingToggles";

type Filter = "all" | "in" | "out";

/** Todas las fotos del viaje por capítulo y escena: un toque las pone o las quita del álbum. */
export function PhotosView({
  state,
  edit,
  onSeeInBook,
}: {
  state: AlbumState;
  edit: EditFn;
  onSeeInBook: (id: string) => void;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const [discarded, setDiscarded] = useState(false);
  const [big, setBig] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const { isIn, set, flush } = usePendingToggles(edit);

  const visible = useCallback(
    (it: AlbumItem) => {
      const inside = isIn(it);
      if (it.reason && !discarded && !inside) return false;
      return filter === "all" || (filter === "in") === inside;
    },
    [filter, discarded, isIn],
  );

  const groups = useMemo(() => {
    const byScene = new Map<string, AlbumItem[]>();
    const lost: AlbumItem[] = [];
    for (const it of state.items) {
      if (it.scene === null) lost.push(it);
      else byScene.set(it.scene, [...(byScene.get(it.scene) ?? []), it]);
    }
    return { byScene, lost };
  }, [state.items]);

  const order = useMemo(
    () =>
      [
        ...state.chapters.flatMap((c) => c.scenes.flatMap((s) => groups.byScene.get(s.id) ?? [])),
        ...groups.lost,
      ].filter(visible),
    [state.chapters, groups, visible],
  );
  const count = state.items.filter(isIn).length;
  const current = open ? state.items.find((i) => i.id === open) : undefined;
  const at = order.findIndex((i) => i.id === open); // -1: abierta, pero el filtro ya no la muestra
  const tile = big
    ? "grid-cols-[repeat(auto-fill,minmax(220px,1fr))]"
    : "grid-cols-[repeat(auto-fill,minmax(124px,1fr))]";

  const grid = (items: AlbumItem[]) => (
    <div className={`grid gap-2 ${tile}`}>
      {items.map((it) => (
        <PhotoTile
          key={it.id}
          item={it}
          inside={isIn(it)}
          onToggle={() => set([it], !isIn(it))}
          onOpen={() => setOpen(it.id)}
        />
      ))}
    </div>
  );

  return (
    <section aria-label="Fotos del álbum">
      <div className="sticky top-0 z-30 -mx-2 mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 bg-stone-50/95 px-2 py-2.5 backdrop-blur dark:bg-stone-950/95">
        <div className="w-96">
          <Segmented<Filter>
            label="Qué fotos ver"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "all", label: "Todas" },
              { value: "in", label: `En el álbum · ${count}` },
              { value: "out", label: "Sin elegir" },
            ]}
          />
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={discarded}
            onChange={(e) => setDiscarded(e.target.checked)}
            className="accent-accent"
          />
          Ver descartadas ({state.items.filter((i) => i.reason && !isIn(i)).length})
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={big}
            onChange={(e) => setBig(e.target.checked)}
            className="accent-accent"
          />
          Miniaturas grandes
        </label>
        <nav aria-label="Ir a un capítulo" className="ml-auto flex flex-wrap gap-1">
          {state.chapters.map((c) => (
            <a
              key={c.id}
              href={`#cap-${c.id}`}
              className="rounded-md px-2 py-1 text-sm text-stone-600 hover:bg-stone-200/70 dark:text-stone-300 dark:hover:bg-stone-800"
            >
              {c.name}
            </a>
          ))}
        </nav>
      </div>

      {state.chapters.map((c) => {
        const all = c.scenes.flatMap((s) => groups.byScene.get(s.id) ?? []);
        if (!all.some(visible)) return null;
        return (
          <section key={c.id} id={`cap-${c.id}`} className="mb-10 scroll-mt-16">
            <header className="mb-3 flex flex-wrap items-baseline gap-x-3 border-b border-stone-200 pb-1.5 dark:border-stone-800">
              <h3 className="text-xl font-semibold tracking-tight">
                <InlineText
                  label="Nombre del capítulo"
                  value={c.name}
                  auto={c.auto_name ?? c.name}
                  onSave={(v) => void edit({ op: "text", key: c.key, value: v })}
                />
              </h3>
              <span className="text-sm text-stone-500">
                {c.dates} · {all.filter(isIn).length} en el álbum de {all.length}
              </span>
            </header>
            {c.scenes.map((s) => {
              const scene = groups.byScene.get(s.id) ?? [];
              const items = scene.filter(visible);
              if (!items.length) return null;
              return (
                <div key={s.id} className="mb-5">
                  <div className="mb-1.5 flex flex-wrap items-baseline gap-x-3 text-sm">
                    <h4 className="font-medium">
                      <InlineText
                        label="Nombre de la escena"
                        value={s.generic ? "" : s.name}
                        auto={s.auto_name ?? ""}
                        placeholder="Sin nombre"
                        onSave={(v) => void edit({ op: "text", key: s.key, value: v })}
                      />
                    </h4>
                    <span className="text-stone-500">
                      {s.label} · {scene.filter(isIn).length} de {scene.length}
                    </span>
                    <button
                      type="button"
                      className="text-xs text-stone-500 hover:text-accent hover:underline"
                      onClick={() => set(items.filter(isIn), false)}
                      hidden={!items.some(isIn)}
                    >
                      Quitar todas
                    </button>
                  </div>
                  {grid(items)}
                </div>
              );
            })}
          </section>
        );
      })}

      {groups.lost.some(visible) && (
        <section className="mb-10">
          <h3 className="mb-1 text-xl font-semibold tracking-tight">Sin fecha o de otro viaje</h3>
          <p className="mb-3 text-sm text-stone-500">
            Si añades una, irá al capítulo más cercano por lugar o al último.
          </p>
          {grid(groups.lost.filter(visible))}
        </section>
      )}
      {!order.length && <p className="mt-10 text-center text-stone-500">No hay fotos con este filtro.</p>}

      {current && (
        <Lightbox
          item={current}
          inside={isIn(current)}
          chapter={current.chapter !== null ? state.chapters[current.chapter]?.name : undefined}
          scene={state.chapters.flatMap((c) => c.scenes).find((s) => s.id === current.scene)?.name}
          position={at < 0 ? "Fuera del filtro" : `${at + 1} de ${order.length}`}
          onToggle={() => set([current], !isIn(current))}
          onRole={(role) => {
            void flush();
            void edit({ op: "role", role, id: current.id });
          }}
          onSeeInBook={current.role ? () => onSeeInBook(current.id) : undefined}
          onStep={(d) => {
            const next = order[clamp(Math.max(0, at) + d, 0, order.length - 1)];
            if (next) setOpen(next.id);
          }}
          onClose={() => setOpen(null)}
        />
      )}
    </section>
  );
}
