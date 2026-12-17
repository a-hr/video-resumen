import { useEffect, useState } from "react";
import { messageOf } from "@/shared/api/http";
import { Button } from "@/shared/ui/Button";
import { Segmented } from "@/shared/ui/Segmented";
import { Spinner } from "@/shared/ui/Spinner";
import { albumApi } from "../api";
import { Section } from "../components/Section";
import type { LiveStrip, PhotoEl } from "../types";
import type { EditFn } from "../useAlbum";

type Mode = "photo" | "frame" | "sequence";
const SEQUENCE = 4;
const modeOf = (times: number[] | null): Mode =>
  !times ? "photo" : times.length === 1 ? "frame" : "sequence";

/** Live Photo: la foto, otro instante de su vídeo o una secuencia de cuatro en el mismo hueco. */
export function LivePanel({
  folder,
  photo,
  times,
  busy,
  edit,
}: {
  folder: string;
  photo: PhotoEl;
  times: number[] | null;
  busy: boolean;
  edit: EditFn;
}) {
  const id = photo.photo_id;
  const [mode, setMode] = useState<Mode>(modeOf(times));
  const [strip, setStrip] = useState<LiveStrip | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<number[] | null>(null); // null: los que ya hay o los propuestos
  const now = JSON.stringify(times);
  const [saved, setSaved] = useState(now);
  if (now !== saved) {
    setSaved(now);
    setMode(modeOf(times));
    setPicked(null);
  }

  const open = mode !== "photo";
  useEffect(() => {
    if (!open || strip) return;
    let live = true;
    albumApi.live(folder, id).then(
      (s) => {
        if (!live) return;
        setStrip(s);
        setError(null);
      },
      (e) => live && setError(messageOf(e)),
    );
    return () => {
      live = false;
    };
  }, [open, strip, folder, id]);

  const canSequence = photo.role !== "cover" && photo.pages.length === 1;
  const sequence = picked ?? (times?.length === SEQUENCE ? times : strip?.sequence) ?? [];
  const chosen = mode !== "frame" ? sequence : times?.length === 1 ? times : [];
  const toggle = (t: number) => {
    if (mode === "frame") void edit({ op: "frames", id, times: [t] });
    else setPicked(chosen.includes(t) ? chosen.filter((x) => x !== t) : [...chosen, t].sort((a, b) => a - b));
  };
  const changed = JSON.stringify(chosen) !== saved;

  return (
    <Section title="Live Photo">
      <Segmented<Mode>
        label="Qué se imprime de esta Live Photo"
        value={mode}
        onChange={(m) => {
          setMode(m);
          if (m === "photo" && times) void edit({ op: "frames", id, times: null });
        }}
        options={[
          { value: "photo", label: "Foto" },
          { value: "frame", label: "Instante" },
          ...(canSequence || mode === "sequence" ? [{ value: "sequence" as const, label: "Secuencia" }] : []),
        ]}
      />
      {open && (
        <div className="mt-3">
          {error ? (
            <p role="alert" className="text-sm text-warn">
              {error}
            </p>
          ) : !strip ? (
            <Spinner />
          ) : (
            <>
              <p className="mb-2 text-xs text-stone-500">
                {mode === "frame"
                  ? "Elige el instante. El vídeo tiene menos resolución que la foto: mejor en huecos pequeños."
                  : `Cuatro momentos en el hueco de la foto · ${chosen.length} de ${SEQUENCE}`}
              </p>
              <div className="grid grid-cols-4 gap-1.5">
                {strip.frames.map((f) => {
                  const order = chosen.indexOf(f.t);
                  const on = order >= 0;
                  return (
                    <button
                      key={f.t}
                      type="button"
                      aria-label={`Instante ${f.t.toLocaleString("es-ES")} segundos`}
                      aria-pressed={on}
                      disabled={busy || (mode === "sequence" && !on && chosen.length >= SEQUENCE)}
                      onClick={() => toggle(f.t)}
                      className={`relative aspect-3/4 overflow-hidden rounded-md disabled:opacity-50 ${
                        on ? "ring-3 ring-accent" : "hover:ring-2 hover:ring-accent/60"
                      }`}
                    >
                      <img src={f.url} alt="" draggable={false} className="size-full object-cover" />
                      {on && mode === "sequence" && (
                        <span className="absolute top-1 left-1 grid size-5 place-items-center rounded-full bg-accent text-[11px] font-semibold text-white">
                          {order + 1}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
              {mode === "sequence" && changed && (
                <Button
                  className="mt-3 w-full"
                  disabled={busy || chosen.length !== SEQUENCE}
                  onClick={() => void edit({ op: "frames", id, times: chosen })}
                >
                  Poner la secuencia
                </Button>
              )}
              {mode === "sequence" && times?.length === SEQUENCE && !canSequence && (
                <p className="mt-2 text-sm text-warn">
                  En la portada y a doble página se imprime la foto, no la secuencia.
                </p>
              )}
            </>
          )}
        </div>
      )}
    </Section>
  );
}
