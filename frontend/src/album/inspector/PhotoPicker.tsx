import { useMemo, useState } from "react";
import { fmtDate } from "@/shared/lib/format";
import { ALBUM_PHOTO_MIME } from "../lib/dnd";
import type { AlbumItem, AlbumState } from "../types";

/** Fotos que no están en el álbum, las de la misma escena primero y las mejores delante. */
export function PhotoPicker({
  state,
  near,
  anyChapter,
  busy,
  onPick,
}: {
  state: AlbumState;
  near: AlbumItem;
  anyChapter?: boolean;
  busy: boolean;
  onPick: (id: string) => void;
}) {
  const [discarded, setDiscarded] = useState(false);
  const [limit, setLimit] = useState(24);
  const groups = useMemo(() => {
    const free = state.items
      .filter((i) => !i.role && (discarded || !i.reason) && i.chapter !== null)
      .sort((a, b) => Number(!!a.reason) - Number(!!b.reason) || b.score - a.score);
    const scene = free.filter((i) => i.scene === near.scene);
    const chapter = free.filter((i) => i.scene !== near.scene && i.chapter === near.chapter);
    const rest = anyChapter ? free.filter((i) => i.chapter !== near.chapter) : [];
    return [
      { label: "De la misma escena", items: scene },
      { label: "Del capítulo", items: chapter },
      { label: "Del resto del viaje", items: rest },
    ].filter((g) => g.items.length);
  }, [state.items, near, anyChapter, discarded]);
  let left = limit;
  const total = groups.reduce((n, g) => n + g.items.length, 0);
  return (
    <div className="mt-3">
      <label className="mb-2 flex items-center gap-2 text-xs">
        <input
          type="checkbox"
          checked={discarded}
          onChange={(e) => setDiscarded(e.target.checked)}
          className="accent-accent"
        />
        Incluir descartadas (borrosas, repetidas…)
      </label>
      {groups.map((g) => {
        const items = g.items.slice(0, Math.max(0, left));
        left -= items.length;
        if (!items.length) return null;
        return (
          <div key={g.label} className="mb-2">
            <p className="mb-1 text-xs text-stone-500">{g.label}</p>
            <div className="grid grid-cols-4 gap-1.5">
              {items.map((i) => (
                <button
                  key={i.id}
                  type="button"
                  draggable
                  onDragStart={(e) => e.dataTransfer.setData(ALBUM_PHOTO_MIME, i.id)}
                  disabled={busy}
                  onClick={() => onPick(i.id)}
                  title={`${i.id} · ${fmtDate(i.taken_at)}${i.reason ? ` · ${i.reason.label}` : ""}`}
                  className="aspect-square overflow-hidden rounded-md hover:ring-2 hover:ring-accent disabled:opacity-60"
                >
                  <img
                    src={i.thumb}
                    alt={i.id}
                    loading="lazy"
                    draggable={false}
                    className="size-full object-cover"
                  />
                </button>
              ))}
            </div>
          </div>
        );
      })}
      {total === 0 && (
        <p className="text-sm text-stone-500">
          No quedan más fotos {discarded ? "" : "buenas "}en este capítulo.
        </p>
      )}
      {total > limit && (
        <button
          type="button"
          className="text-xs text-accent hover:underline"
          onClick={() => setLimit(limit + 48)}
        >
          Ver más ({total - limit})
        </button>
      )}
    </div>
  );
}
