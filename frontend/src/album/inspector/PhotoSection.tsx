import { fmtDate } from "@/shared/lib/format";
import { Button } from "@/shared/ui/Button";
import { Section } from "../components/Section";
import { ROLE_LABEL } from "../lib/model";
import type { AlbumItem, AlbumState, PhotoEl, Role } from "../types";
import type { EditFn } from "../useAlbum";
import { PhotoPicker } from "./PhotoPicker";

const ROLES: { role: Exclude<Role, "body">; label: string; title?: string }[] = [
  { role: "cover", label: "Portada" },
  { role: "hero", label: "Abrir capítulo", title: "Abre el capítulo con esta foto" },
  { role: "closer", label: "Cierre" },
];

/** La foto elegida: encuadrarla, cambiarla por otra, darle un papel o quitarla. */
export function PhotoSection({
  state,
  photo,
  item,
  busy,
  edit,
  replacing,
  onReplacing,
  onSelect,
  onCrop,
}: {
  state: AlbumState;
  photo: PhotoEl;
  item: AlbumItem;
  busy: boolean;
  edit: EditFn;
  replacing: boolean;
  onReplacing: (open: boolean) => void;
  onSelect: (id: string | null) => void;
  onCrop: () => void;
}) {
  return (
    <Section
      title="Foto"
      aside={
        <button
          type="button"
          className="text-xs text-stone-500 hover:underline"
          onClick={() => onSelect(null)}
        >
          Ver el pliego
        </button>
      }
    >
      <div className="mb-3 flex gap-3">
        <img src={item.thumb} alt="" className="size-20 flex-none rounded-md object-cover" />
        <p className="min-w-0 text-sm">
          <span className="font-medium">{item.id}</span>
          {photo.role !== "body" && (
            <span className="ml-1.5 rounded bg-amber-600 px-1.5 py-0.5 text-[11px] text-white">
              {ROLE_LABEL[photo.role]}
            </span>
          )}
          <br />
          <span className="text-stone-500">
            {fmtDate(item.taken_at)}
            <br />
            {Math.round(photo.dpi)} ppp · se ve el {Math.round(photo.kept * 100)} %
          </span>
        </p>
      </div>
      {photo.warnings.length > 0 && <p className="mb-3 text-sm text-warn">{photo.warnings.join(" · ")}</p>}
      <div className="grid grid-cols-2 gap-2">
        <Button
          variant="secondary"
          onClick={onCrop}
          disabled={busy || photo.frames.length > 0}
          title={photo.frames.length ? "En una secuencia, cada fotograma se encuadra solo" : undefined}
        >
          Encuadrar
        </Button>
        <Button variant={replacing ? "primary" : "secondary"} onClick={() => onReplacing(!replacing)}>
          Cambiar foto
        </Button>
        {ROLES.filter((r) => r.role !== photo.role).map(({ role, label, title }) => (
          <Button
            key={role}
            variant="secondary"
            disabled={busy}
            title={title}
            onClick={() => void edit({ op: "role", role, id: item.id })}
          >
            {label}
          </Button>
        ))}
        <Button
          variant="secondary"
          className="text-red-700 dark:text-red-400"
          disabled={busy}
          onClick={() => void edit({ op: "remove", id: item.id })}
        >
          Quitar
        </Button>
      </div>
      {replacing && (
        <PhotoPicker
          state={state}
          near={item}
          anyChapter={photo.role === "cover" || photo.role === "closer"}
          busy={busy}
          onPick={(id) =>
            void edit({ op: "replace", old: item.id, new: id }).then((ok) => ok && onSelect(id))
          }
        />
      )}
    </Section>
  );
}
