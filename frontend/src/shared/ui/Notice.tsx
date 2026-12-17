import type { ReactNode } from "react";

const TONES = {
  error: "bg-red-50 text-red-700 dark:bg-red-950/50 dark:text-red-300",
  warning: "bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300",
};

/** Aviso en una banda de color. Los errores se anuncian a los lectores de pantalla. */
export function Notice({
  tone,
  className = "",
  onClose,
  children,
}: {
  tone: keyof typeof TONES;
  className?: string;
  onClose?: () => void;
  children: ReactNode;
}) {
  return (
    <div
      role={tone === "error" ? "alert" : undefined}
      className={`flex items-center justify-between gap-3 rounded-lg px-3 py-2 text-sm ${TONES[tone]} ${className}`}
    >
      <div className="min-w-0 flex-1">{children}</div>
      {onClose && (
        <button type="button" onClick={onClose} aria-label="Cerrar aviso">
          ✕
        </button>
      )}
    </div>
  );
}
