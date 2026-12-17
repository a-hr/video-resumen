import { fmtDate } from "@/shared/lib/format";
import { ROLE_LABEL } from "../lib/model";
import type { AlbumItem } from "../types";

/** Una foto de la rejilla: tocarla la pone o la quita del álbum. */
export function PhotoTile({
  item,
  inside,
  onToggle,
  onOpen,
}: {
  item: AlbumItem;
  inside: boolean;
  onToggle: () => void;
  onOpen: () => void;
}) {
  return (
    <figure
      className={`group relative overflow-hidden rounded-lg [contain-intrinsic-size:124px] [content-visibility:auto] ${
        inside ? "ring-3 ring-accent" : "ring-1 ring-stone-200 dark:ring-stone-800"
      }`}
    >
      <button
        type="button"
        aria-pressed={inside}
        aria-label={`${item.id}: ${inside ? "quitar del álbum" : "añadir al álbum"}`}
        title={`${item.id} · ${fmtDate(item.taken_at)}`}
        onClick={onToggle}
        className="block aspect-square w-full bg-stone-200 dark:bg-stone-800"
      >
        <img
          src={item.thumb}
          alt=""
          loading="lazy"
          decoding="async"
          className={`size-full object-cover transition ${inside ? "" : "opacity-55 group-hover:opacity-90"} ${item.reason && !inside ? "grayscale" : ""}`}
        />
      </button>
      <span
        aria-hidden
        className={`pointer-events-none absolute top-1.5 left-1.5 grid size-5 place-items-center rounded-full text-xs font-bold ${
          inside
            ? "bg-accent text-white"
            : "border-2 border-white/90 bg-black/25 opacity-0 group-hover:opacity-100"
        }`}
      >
        {inside ? "✓" : ""}
      </span>
      {inside && item.role && item.role !== "body" && (
        <span className="pointer-events-none absolute top-1.5 left-8 rounded-md bg-amber-600 px-1.5 py-0.5 text-[11px] font-medium text-white">
          {ROLE_LABEL[item.role]}
        </span>
      )}
      {item.reason && !inside && (
        <span
          title={item.reason.detail}
          className="pointer-events-none absolute inset-x-0 bottom-0 truncate bg-black/65 px-1.5 py-0.5 text-[11px] text-white"
        >
          {item.reason.label}
        </span>
      )}
      <button
        type="button"
        aria-label={`Ver ${item.id} en grande`}
        title="Ver en grande"
        onClick={onOpen}
        className="absolute top-1 right-1 grid size-7 place-items-center rounded-md bg-black/60 text-sm text-white opacity-0 transition group-hover:opacity-100 hover:bg-black/85 focus-visible:opacity-100 touch:opacity-100"
      >
        ⤢
      </button>
    </figure>
  );
}
