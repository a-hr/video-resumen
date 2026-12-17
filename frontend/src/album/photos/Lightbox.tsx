import { fmtDate } from "@/shared/lib/format";
import { Button } from "@/shared/ui/Button";
import { CloseButton, Modal } from "@/shared/ui/Modal";
import { ROLE_LABEL } from "../lib/model";
import type { AlbumItem } from "../types";

/** Una foto en grande, con lo que se puede hacer con ella en el álbum. */
export function Lightbox({
  item,
  inside,
  chapter,
  scene,
  position,
  onToggle,
  onRole,
  onSeeInBook,
  onStep,
  onClose,
}: {
  item: AlbumItem;
  inside: boolean;
  chapter?: string;
  scene?: string;
  position: string;
  onToggle: () => void;
  onRole: (role: "cover" | "hero" | "closer") => void;
  onSeeInBook?: () => void;
  onStep: (delta: number) => void;
  onClose: () => void;
}) {
  return (
    <Modal
      label={`Foto ${item.id}`}
      onClose={onClose}
      onKey={(e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          e.preventDefault();
          onStep(e.key === "ArrowRight" ? 1 : -1);
        } else if (e.key === " " && !(e.target instanceof HTMLButtonElement)) {
          e.preventDefault();
          onToggle();
        }
      }}
    >
      <div className="flex h-[88vh] w-[90vw] max-w-[1500px] flex-col lg:flex-row" tabIndex={-1} autoFocus>
        <div className="relative min-h-0 min-w-0 flex-1 bg-black">
          <img src={item.image} alt={item.id} className="size-full object-contain" />
          {[-1, 1].map((d) => (
            <button
              key={d}
              type="button"
              aria-label={d < 0 ? "Anterior" : "Siguiente"}
              onClick={() => onStep(d)}
              className={`absolute top-1/2 grid size-11 -translate-y-1/2 place-items-center rounded-full bg-black/50 text-xl text-white hover:bg-black/80 ${d < 0 ? "left-3" : "right-3"}`}
            >
              {d < 0 ? "‹" : "›"}
            </button>
          ))}
        </div>
        <div className="flex w-full flex-col gap-2.5 overflow-y-auto p-5 lg:w-72">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="font-semibold">{item.id}</p>
              <p className="text-sm text-stone-500">{position}</p>
            </div>
            <CloseButton onClick={onClose} />
          </div>
          <p className="text-sm">
            {fmtDate(item.taken_at)}
            {chapter && (
              <>
                <br />
                {chapter}
                {scene && scene !== chapter && ` · ${scene}`}
              </>
            )}
          </p>
          <p className="text-sm text-stone-500">
            {inside ? (item.role ? ROLE_LABEL[item.role] : "En el álbum") : "No está en el álbum"}
            {item.reason && (
              <>
                <br />
                La app la descartó: {item.reason.label.toLowerCase()}
                {item.reason.detail && ` (${item.reason.detail})`}
              </>
            )}
          </p>
          <Button onClick={onToggle} variant={inside ? "secondary" : "primary"}>
            {inside ? "Quitar del álbum" : "Añadir al álbum"}
          </Button>
          {item.chapter !== null && (
            <>
              <Button variant="secondary" disabled={item.role === "cover"} onClick={() => onRole("cover")}>
                Usar como portada
              </Button>
              <Button variant="secondary" disabled={item.role === "hero"} onClick={() => onRole("hero")}>
                Abrir «{chapter}» con ella
              </Button>
              <Button variant="secondary" disabled={item.role === "closer"} onClick={() => onRole("closer")}>
                Usar de cierre
              </Button>
            </>
          )}
          {onSeeInBook && (
            <Button variant="ghost" onClick={onSeeInBook}>
              Ver en la maqueta →
            </Button>
          )}
          <p className="mt-auto pt-3 text-xs text-stone-500">← → para pasar · espacio para poner o quitar</p>
        </div>
      </div>
    </Modal>
  );
}
