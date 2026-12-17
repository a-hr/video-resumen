import { useId } from "react";

/** Elegir una opción entre pocas: botones de radio, con sus flechas de teclado, en una sola barra. */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  const name = useId();
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className="flex rounded-lg bg-stone-200/70 p-0.5 dark:bg-stone-800"
    >
      {options.map((o) => (
        <label
          key={o.value}
          className={`relative flex flex-1 items-center justify-center rounded-md px-2.5 py-1.5 text-center text-sm transition select-none has-focus-visible:ring-2 has-focus-visible:ring-accent ${
            value === o.value
              ? "bg-white font-medium text-stone-900 shadow-sm dark:bg-stone-600 dark:text-white"
              : "text-stone-600 hover:text-stone-900 dark:text-stone-400 dark:hover:text-white"
          }`}
        >
          <input
            type="radio"
            name={name}
            value={o.value}
            checked={value === o.value}
            onChange={() => onChange(o.value)}
            className="sr-only"
          />
          {o.label}
        </label>
      ))}
    </div>
  );
}
