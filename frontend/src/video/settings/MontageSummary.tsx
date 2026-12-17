import { fmtTime } from "@/shared/lib/format";
import { Spinner } from "@/shared/ui/Spinner";
import type { TimelineSummary } from "../types";

/** Cómo queda el montaje con la canción y los ajustes de ahora. */
export function MontageSummary({
  hasSong,
  summary,
  error,
  updating,
}: {
  hasSong: boolean;
  summary: TimelineSummary | null;
  error: string | null;
  updating: boolean;
}) {
  return (
    <div className="rounded-xl bg-stone-100 px-3.5 py-3 text-sm dark:bg-stone-900" aria-live="polite">
      {!hasSong ? (
        <span className="text-stone-500">Elige una canción para ver el montaje.</span>
      ) : updating ? (
        <span className="flex items-center gap-2 text-stone-500">
          <Spinner /> Ajustando el montaje al ritmo…
        </span>
      ) : error ? (
        <span className="text-red-600">{error}</span>
      ) : summary ? (
        <>
          <div className="font-medium tabular-nums">
            {summary.shots} planos · {summary.duration.toFixed(1)} s · {Math.round(summary.tempo)} BPM
          </div>
          <div className="mt-0.5 text-xs text-stone-500">
            Desde el {fmtTime(summary.start)} de la canción · {summary.live} en movimiento
            {summary.crossfades > 0 && ` · ${summary.crossfades} fundidos`}
          </div>
          {summary.notes.map((n) => (
            <div key={n} className="mt-1 text-xs text-amber-700 dark:text-amber-400">
              ⚠ {n}
            </div>
          ))}
        </>
      ) : null}
    </div>
  );
}
