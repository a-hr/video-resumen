import type { DragEvent, KeyboardEvent, MouseEvent } from "react";
import { ALBUM_PHOTO_MIME } from "../lib/dnd";
import { seriousWarnings } from "../lib/model";
import type { PhotoEl } from "../types";
import { box } from "./geometry";
import { CroppedImage, WarpedImage } from "./images";

export type SpreadActions = {
  selectedPhoto?: string | null;
  onPhoto?: (id: string) => void;
  /** Soltar una foto (arrastrada de este pliego, de otro o de la lista) encima de otra. */
  onDropPhoto?: (dragged: string, target: string) => void;
};

/** Una foto del libro. Con `actions` se puede tocar y arrastrar sobre otra. */
export function SpreadPhoto({
  el,
  dx,
  small,
  actions,
  dpiMin,
}: {
  el: PhotoEl;
  dx: number;
  small: boolean;
  actions?: SpreadActions;
  dpiMin: number;
}) {
  const selected = actions?.selectedPhoto === el.photo_id;
  const src = (image: PhotoEl["image"]) => (small ? image.thumb : image.work);
  const body = el.frames.length ? (
    el.frames.map((f) => (
      <div
        key={f.t}
        className="overflow-hidden"
        style={box([f.rect[0] - el.rect[0], f.rect[1] - el.rect[1], f.rect[2], f.rect[3]])}
      >
        <CroppedImage src={src(f.image)} crop={f.crop} alt={el.photo_id} />
      </div>
    ))
  ) : el.quad ? (
    <WarpedImage src={src(el.image)} quad={el.quad} alt={el.photo_id} />
  ) : (
    <CroppedImage src={src(el.image)} crop={el.crop} alt={el.photo_id} />
  );
  const back = el.frames.length ? "" : "bg-stone-300";
  if (!actions?.onPhoto) {
    return (
      <div className={`overflow-hidden ${back}`} style={box(el.rect, dx)}>
        {body}
      </div>
    );
  }
  const serious = seriousWarnings(el);
  return (
    // div y no button: Firefox no deja arrastrar botones
    <div
      role="button"
      tabIndex={0}
      aria-label={`Foto ${el.photo_id}`}
      aria-pressed={selected}
      draggable
      onDragStart={(e: DragEvent) => {
        e.dataTransfer.setData(ALBUM_PHOTO_MIME, el.photo_id);
        e.dataTransfer.effectAllowed = "move";
      }}
      onDragOver={(e: DragEvent) => {
        if (e.dataTransfer.types.includes(ALBUM_PHOTO_MIME)) {
          e.preventDefault();
          e.currentTarget.setAttribute("data-over", "");
        }
      }}
      onDragLeave={(e: DragEvent) => e.currentTarget.removeAttribute("data-over")}
      onDrop={(e: DragEvent) => {
        e.currentTarget.removeAttribute("data-over");
        const id = e.dataTransfer.getData(ALBUM_PHOTO_MIME);
        if (id && id !== el.photo_id) actions.onDropPhoto?.(id, el.photo_id);
      }}
      onClick={(e: MouseEvent) => {
        e.stopPropagation();
        actions.onPhoto!(el.photo_id);
      }}
      onKeyDown={(e: KeyboardEvent) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          actions.onPhoto!(el.photo_id);
        }
      }}
      className={`pointer-events-auto block cursor-pointer overflow-hidden ${back} outline-none focus-visible:z-10 focus-visible:ring-4 focus-visible:ring-accent data-over:z-10 data-over:ring-4 data-over:ring-live ${
        selected ? "z-10 ring-4 ring-accent" : "hover:z-10 hover:ring-2 hover:ring-accent/60"
      }`}
      style={box(el.rect, dx)}
    >
      {body}
      {serious.length > 0 && (
        <span
          title={serious.join("\n")}
          className="absolute top-1/2 left-1/2 -translate-1/2 rounded-md bg-amber-600 px-1.5 py-0.5 text-[11px] font-semibold text-white"
        >
          ⚠ {el.dpi < dpiMin ? `${Math.round(el.dpi)} ppp` : serious[0]}
        </span>
      )}
    </div>
  );
}
