import type { ReactNode } from "react";

/** Apartado del panel de edición. */
export function Section({
  title,
  children,
  aside,
}: {
  title: string;
  children: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <section className="border-t border-stone-200 pt-3 first:border-0 first:pt-0 dark:border-stone-800">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h3 className="text-xs font-semibold tracking-wide text-stone-500 uppercase">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  );
}
