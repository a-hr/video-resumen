import type { ReactNode } from "react";

/** Tarjeta para cuando aún no hay nada que enseñar: qué pasa, por qué y qué se puede hacer. */
export function EmptyCard({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-2xl bg-white p-8 text-center ring-1 ring-stone-200 dark:bg-stone-900 dark:ring-stone-800">
      <p className="mb-1 text-lg font-medium">{title}</p>
      {children && <div className="mx-auto mb-4 max-w-xl text-sm text-stone-500">{children}</div>}
      {action}
    </div>
  );
}
