import { useState } from "react";
import { Section } from "../components/Section";
import { photosOf } from "../lib/model";
import type { AlbumState, PhotoEl, Spread } from "../types";
import type { EditFn } from "../useAlbum";
import { Alternatives } from "./Alternatives";
import { CompositionSection } from "./CompositionSection";
import { LivePanel } from "./LivePanel";
import { PhotoPicker } from "./PhotoPicker";
import { PhotoSection } from "./PhotoSection";
import { TextsSection } from "./TextsSection";

/** Panel de edición del pliego elegido y, si hay una, de su foto. */
export function Inspector({
  state,
  spread,
  photo,
  busy,
  edit,
  onSelect,
  onCrop,
}: {
  state: AlbumState;
  spread: Spread;
  photo: PhotoEl | null;
  busy: boolean;
  edit: EditFn;
  onSelect: (id: string | null) => void;
  onCrop: () => void;
}) {
  // El selector de fotos es de lo que se estaba editando: al pasar a otra foto o pliego, se cierra
  const here = `${spread.index}:${photo?.photo_id ?? ""}`;
  const [picking, setPicking] = useState<{ what: "replace" | "add"; at: string } | null>(null);
  if (picking && picking.at !== here) setPicking(null);
  const open = picking?.at === here ? picking.what : null;
  const toggle = (what: "replace" | "add", on: boolean) => setPicking(on ? { what, at: here } : null);

  const photos = photosOf(spread);
  const body = spread.kind === "body";
  const item = photo && state.items.find((i) => i.id === photo.photo_id);
  const near = state.items.find((i) => i.id === photos[0]?.photo_id);
  const pages = spread.pages.filter((p) => p !== null);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">
          {pages.length > 1 ? `Páginas ${pages.join("–")}` : `Página ${pages[0]}`}
        </h2>
        {body && <LockButton spread={spread} busy={busy} edit={edit} />}
      </div>

      {photo && item && (
        <PhotoSection
          state={state}
          photo={photo}
          item={item}
          busy={busy}
          edit={edit}
          replacing={open === "replace"}
          onReplacing={(on) => toggle("replace", on)}
          onSelect={onSelect}
          onCrop={onCrop}
        />
      )}
      {photo && item?.kind === "live" && (
        <LivePanel
          key={item.id}
          folder={state.folder}
          photo={photo}
          times={state.frames[item.id] ?? null}
          busy={busy}
          edit={edit}
        />
      )}
      {!body && <CompositionSection spread={spread} busy={busy} edit={edit} />}
      <TextsSection texts={spread.texts} edit={edit} />
      {body && <Alternatives state={state} spread={spread} busy={busy} edit={edit} />}

      {body && near && photos.length < state.limits.max_photos && (
        <Section
          title="Añadir una foto a este pliego"
          aside={
            <button
              type="button"
              className="text-xs text-accent hover:underline"
              onClick={() => toggle("add", open !== "add")}
            >
              {open === "add" ? "Cerrar" : "Elegir"}
            </button>
          }
        >
          {open === "add" && (
            <PhotoPicker
              state={state}
              near={near}
              busy={busy}
              onPick={(id) => void edit({ op: "add", spread: spread.index, id })}
            />
          )}
        </Section>
      )}
    </div>
  );
}

function LockButton({ spread, busy, edit }: { spread: Spread; busy: boolean; edit: EditFn }) {
  return (
    <button
      type="button"
      aria-pressed={spread.locked}
      disabled={busy}
      title="Un pliego fijado no cambia al recolocar el libro ni recibe fotos nuevas"
      onClick={() => void edit({ op: "lock", spread: spread.index, value: !spread.locked })}
      className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ${
        spread.locked
          ? "bg-accent text-white ring-accent"
          : "ring-stone-300 hover:bg-stone-100 dark:ring-stone-700 dark:hover:bg-stone-800"
      }`}
    >
      {spread.locked ? "🔒 Fijado" : "Fijar pliego"}
    </button>
  );
}
