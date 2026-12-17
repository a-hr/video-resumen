import { useState } from "react";
import { readStored, writeStored } from "@/shared/lib/storage";
import type { Job } from "@/shared/types";
import { Button } from "@/shared/ui/Button";
import { inputClass } from "@/shared/ui/Field";
import { JobProgress } from "@/shared/ui/JobProgress";
import { CloseButton, Modal } from "@/shared/ui/Modal";
import { Notice } from "@/shared/ui/Notice";
import { Segmented } from "@/shared/ui/Segmented";
import type { ExportOptions } from "../api";
import type { PrintState } from "../types";

const KIND = { interior: "Interior", cubierta: "Cubierta" };
const CHECK = {
  error: { mark: "✗", cls: "text-red-700 dark:text-red-400" },
  warning: { mark: "⚠", cls: "text-warn" },
  ok: { mark: "✓", cls: "text-emerald-700 dark:text-emerald-400" },
};
const num = (v: number) => v.toLocaleString("es-ES", { maximumFractionDigits: 1 });

/** PDF de imprenta: tipo de cubierta, progreso, comprobaciones y descargas. */
export function ExportDialog({
  folder,
  pdf,
  job,
  onExport,
  onClose,
}: {
  folder: string;
  pdf: PrintState | null;
  job: Job | null;
  onExport: (options: ExportOptions) => void;
  onClose: () => void;
}) {
  const [wrap, setWrap] = useState(pdf?.spine_mm != null);
  // El ancho que dio la imprenta se recuerda: el PDF no dice si el suyo se puso a mano o se estimó
  const spineKey = `spine:${folder}`;
  const [spine, setSpine] = useState(() => readStored(spineKey) ?? "");
  const running = job?.status === "running";
  const mm = Number(spine.replace(",", "."));
  const bad = wrap && spine.trim() !== "" && !(mm >= 1 && mm <= 80);
  const create = () => {
    if (wrap) writeStored(spineKey, spine.trim() || null);
    onExport({ wrap, spine_mm: wrap && spine.trim() ? mm : null });
  };

  return (
    <Modal label="Exportar PDF" onClose={onClose}>
      <div className="flex max-h-[90vh] w-[min(92vw,560px)] flex-col gap-4 overflow-y-auto p-6">
        <div className="flex items-start justify-between">
          <h3 className="text-lg font-semibold">PDF para imprenta</h3>
          <CloseButton onClick={onClose} />
        </div>

        {running ? (
          <JobProgress job={job} label="Creando el PDF" />
        ) : (
          <>
            <div>
              <p className="mb-1.5 text-sm font-medium">Cubierta</p>
              <Segmented<"front" | "wrap">
                label="Cubierta"
                value={wrap ? "wrap" : "front"}
                onChange={(v) => setWrap(v === "wrap")}
                options={[
                  { value: "front", label: "Solo el frente" },
                  { value: "wrap", label: "Con lomo y contra" },
                ]}
              />
            </div>
            {wrap && (
              <label className="block text-sm">
                <span className="mb-1.5 block font-medium">Ancho del lomo (mm)</span>
                <input
                  inputMode="decimal"
                  value={spine}
                  onChange={(e) => setSpine(e.target.value)}
                  placeholder="Estimado por el nº de páginas"
                  aria-invalid={bad}
                  className={inputClass}
                />
                <span className={`mt-1 block text-xs ${bad ? "text-warn" : "text-stone-500"}`}>
                  {bad
                    ? "Escribe un ancho entre 1 y 80 mm."
                    : "Pídeselo a la imprenta: depende de su papel y sus tapas."}
                </span>
              </label>
            )}
            {job?.status === "error" && (
              <p role="alert" className="text-sm text-red-700 dark:text-red-400">
                {job.error}
              </p>
            )}
            <Button disabled={bad} onClick={create}>
              {pdf ? "Volver a crear el PDF" : "Crear PDF"}
            </Button>
          </>
        )}

        {pdf && !running && (
          <div className="border-t border-stone-200 pt-4 dark:border-stone-800">
            {!pdf.fresh && (
              <Notice tone="warning" className="mb-3">
                Has cambiado el álbum después de crear este PDF. Vuelve a crearlo antes de mandarlo.
              </Notice>
            )}
            <ul className="mb-4 space-y-2">
              {pdf.files.map((f) => (
                <li key={f.name} className="flex items-center justify-between gap-3">
                  <span className="min-w-0 text-sm">
                    <span className="font-medium">{KIND[f.kind]}</span>
                    <span className="text-stone-500">
                      {" "}
                      · {f.size_mm.map(num).join(" × ")} mm
                      {f.kind === "cubierta" && pdf.spine_mm != null && ` · lomo de ${num(pdf.spine_mm)} mm`}
                      {` · ${num(f.bytes / 1e6)} MB`}
                    </span>
                  </span>
                  <a
                    href={f.url}
                    download={f.name}
                    className="flex-none rounded-lg px-3 py-1.5 text-sm font-medium ring-1 ring-stone-300 hover:bg-stone-100 dark:ring-stone-700 dark:hover:bg-stone-800"
                  >
                    Descargar
                  </a>
                </li>
              ))}
            </ul>
            <ul className="space-y-1 text-sm">
              {pdf.checks.map((c, i) => (
                <li key={i} className="flex gap-2">
                  <span aria-hidden className={CHECK[c.level].cls}>
                    {CHECK[c.level].mark}
                  </span>
                  <span>{c.message}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Modal>
  );
}
