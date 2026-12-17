import { useEffect, useRef, useState } from "react";
import { clamp } from "@/shared/lib/math";

const SETTLE_MS = 700;

/** Nº de páginas: se cambia de dos en dos y se aplica al dejar de tocar. */
export function PageStepper({
  pages,
  min,
  max,
  busy,
  onChange,
}: {
  pages: number;
  min: number;
  max: number;
  busy: boolean;
  onChange: (n: number) => Promise<unknown>;
}) {
  const [draft, setDraft] = useState<number | null>(null); // lo pulsado, hasta que el libro lo tenga
  const value = draft ?? pages;
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const step = (d: number) => {
    const next = clamp(value + d, min, Math.max(max, pages));
    setDraft(next === pages ? null : next);
    clearTimeout(timer.current);
    if (next === pages) return;
    timer.current = setTimeout(async () => {
      await onChange(next);
      setDraft((d) => (d === next ? null : d)); // salvo que se haya vuelto a pulsar mientras tanto
    }, SETTLE_MS);
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  const cls =
    "grid size-8 place-items-center rounded-md ring-1 ring-stone-300 hover:bg-stone-100 disabled:opacity-40 dark:ring-stone-700 dark:hover:bg-stone-800";
  return (
    <div
      role="group"
      aria-label="Páginas"
      className="flex items-center gap-2 text-sm"
      title="Cambiar las páginas vuelve a repartir las fotos en los pliegos que no estén fijados"
    >
      <button
        type="button"
        className={cls}
        aria-label="Menos páginas"
        disabled={busy || value <= min}
        onClick={() => step(-2)}
      >
        −
      </button>
      <span className="w-20 text-center tabular-nums">{value} páginas</span>
      <button
        type="button"
        className={cls}
        aria-label="Más páginas"
        disabled={busy || value >= max}
        onClick={() => step(2)}
      >
        +
      </button>
    </div>
  );
}
