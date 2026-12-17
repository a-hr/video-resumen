import type { ReactNode } from "react";
import { useId } from "react";

const labelClass =
  "mb-1.5 block text-xs font-semibold tracking-wide text-stone-500 uppercase dark:text-stone-400";

/** Rótulo de un único control: pulsarlo lo activa. Para varios controles, `FieldGroup`. */
export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className={labelClass}>{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-stone-500 dark:text-stone-400">{hint}</span>}
    </label>
  );
}

export function FieldGroup({ label, children }: { label: string; children: ReactNode }) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id}>
      <span id={id} className={labelClass}>
        {label}
      </span>
      {children}
    </div>
  );
}

export const inputLook =
  "w-full rounded-lg border-0 bg-white text-sm ring-1 ring-stone-300 placeholder:text-stone-400 focus:ring-2 focus:ring-accent focus:outline-none dark:bg-stone-900 dark:ring-stone-700";
export const inputClass = `${inputLook} px-3 py-2`;
