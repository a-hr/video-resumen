import type { Job } from "../types";

/** Avance de un trabajo en marcha, o por qué ha fallado. */
export function JobProgress({ job, label }: { job: Job; label: string }) {
  const pct = Math.round(job.progress * 100);
  const failed = job.status === "error";
  return (
    <div className="rounded-xl bg-white p-4 ring-1 ring-stone-200 dark:bg-stone-900 dark:ring-stone-800">
      <div className="mb-2 flex items-baseline justify-between gap-3 text-sm">
        <span className="font-medium">{failed ? "Algo ha fallado" : label}</span>
        <span className="tabular-nums text-stone-500">
          {pct}% · {job.elapsed.toFixed(0)} s
        </span>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-stone-200 dark:bg-stone-800"
        role="progressbar"
        aria-label={label}
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={`h-full rounded-full transition-all duration-300 ${failed ? "bg-red-500" : "bg-accent"}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      {failed ? (
        <p role="alert" className="mt-2 text-sm whitespace-pre-wrap text-red-600">
          {job.error}
        </p>
      ) : (
        <p className="mt-2 truncate text-xs text-stone-500 dark:text-stone-400">
          {job.phase && <span className="font-medium text-stone-700 dark:text-stone-300">{job.phase}</span>}
          {job.stage && ` · ${job.stage}`}
          {job.detail && ` · ${job.detail}`}
        </p>
      )}
    </div>
  );
}
