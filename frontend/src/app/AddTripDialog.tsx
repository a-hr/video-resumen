import type { FormEvent } from "react";
import { useEffect, useRef, useState } from "react";
import type { ChosenFolder } from "@/shared/api/folders";
import { addTrip, chooseFolder } from "@/shared/api/folders";
import { messageOf } from "@/shared/api/http";
import { Button } from "@/shared/ui/Button";
import { Field, FieldGroup, inputClass } from "@/shared/ui/Field";
import { CloseButton, Modal } from "@/shared/ui/Modal";
import { Spinner } from "@/shared/ui/Spinner";

const MAX_NAME = 60; // el de photos/trips.py

/** Añadir un viaje: la carpeta se elige en una ventana del sistema; el nombre lo escribe el usuario. */
export function AddTripDialog({
  onAdded,
  onClose,
}: {
  onAdded: (name: string) => void;
  onClose: () => void;
}) {
  const [folder, setFolder] = useState<ChosenFolder | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState<"choosing" | "adding" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const opened = useRef<AbortController>(null); // la ventana del sistema que está abierta
  const known = folder?.trip ?? null;

  useEffect(() => () => opened.current?.abort(), []);

  async function choose() {
    opened.current?.abort();
    const { signal } = (opened.current = new AbortController());
    setBusy("choosing");
    setError(null);
    try {
      const chosen = await chooseFolder(signal);
      if (signal.aborted) return;
      if (chosen) {
        setFolder(chosen);
        // El nombre de la carpeta no se propone: casi nunca es el del viaje
        if (chosen.trip !== chosen.folder) setName((written) => written || (chosen.trip ?? ""));
      }
    } catch (e) {
      if (signal.aborted) return;
      setError(messageOf(e));
    }
    setBusy(null);
  }

  async function add(e: FormEvent) {
    e.preventDefault();
    if (!folder || !name.trim() || busy) return;
    setBusy("adding");
    setError(null);
    try {
      onAdded((await addTrip(folder.code, name)).name);
    } catch (e) {
      setError(messageOf(e));
      setBusy(null);
    }
  }

  return (
    <Modal label="Añadir viaje" onClose={onClose}>
      <form
        onSubmit={(e) => void add(e)}
        className="flex max-h-[90vh] w-[min(92vw,460px)] flex-col gap-5 overflow-y-auto p-6"
      >
        <div className="flex items-start justify-between">
          <h3 className="text-lg font-semibold">Añadir viaje</h3>
          <CloseButton onClick={onClose} />
        </div>

        <FieldGroup label="Carpeta con las fotos">
          <div className="flex items-center gap-3">
            <div className="min-w-0 flex-1 text-sm" aria-live="polite">
              {busy === "choosing" ? (
                <span className="flex items-center gap-2 text-stone-500">
                  <Spinner className="flex-none" /> Elígela en la ventana que se ha abierto
                </span>
              ) : folder ? (
                <>
                  <p className="truncate font-medium" title={folder.path}>
                    📁 {folder.folder}
                  </p>
                  <p className="text-xs text-stone-500 dark:text-stone-400">
                    {folder.photos} {folder.photos === 1 ? "foto" : "fotos"}
                  </p>
                </>
              ) : (
                <span className="text-stone-500">Ninguna elegida</span>
              )}
            </div>
            <Button
              variant="secondary"
              className="flex-none"
              disabled={busy === "adding"}
              onClick={() => void choose()}
            >
              {busy === "choosing" ? "Volver a abrirla" : folder ? "Cambiar…" : "Elegir carpeta…"}
            </Button>
          </div>
          <p className="mt-1.5 text-xs text-stone-500 dark:text-stone-400">
            Las fotos se quedan donde están: la app solo las lee.
          </p>
        </FieldGroup>

        <Field label="Nombre del viaje" hint="Será el título del vídeo y del álbum.">
          <input
            className={inputClass}
            value={name}
            maxLength={MAX_NAME}
            placeholder="Por ejemplo: Verano en Oporto"
            onChange={(e) => setName(e.target.value)}
          />
        </Field>

        {known && (
          <p className="text-sm text-stone-600 dark:text-stone-300">
            Esta carpeta ya está en tu lista como «{known}»: solo le cambiarás el nombre.
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm text-red-700 dark:text-red-400">
            {error}
          </p>
        )}

        <div className="flex items-center justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" className="flex-none" disabled={!folder || !name.trim() || busy !== null}>
            {busy === "adding" && <Spinner />} {known ? "Cambiar nombre" : "Añadir viaje"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
