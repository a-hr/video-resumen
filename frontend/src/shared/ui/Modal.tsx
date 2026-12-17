import type { ReactNode } from "react";
import { useEffect, useEffectEvent, useRef } from "react";

/** Ventana modal con el foco dentro; Escape la cierra. */
export function Modal({
  label,
  onClose,
  onKey,
  children,
}: {
  label: string;
  onClose: () => void;
  onKey?: (e: KeyboardEvent) => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const pressedOutside = useRef(false); // y no dentro, soltando fuera: p. ej. al seleccionar un texto
  const listen = useEffectEvent((e: KeyboardEvent) => onKey?.(e));
  useEffect(() => {
    const d = ref.current!;
    const onKeyDown = (e: KeyboardEvent) => listen(e);
    d.showModal();
    document.documentElement.style.overflow = "hidden"; // que la rueda no mueva la página de detrás
    d.addEventListener("keydown", onKeyDown);
    return () => {
      d.removeEventListener("keydown", onKeyDown);
      d.close();
      document.documentElement.style.overflow = "";
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={label}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onPointerDown={(e) => {
        pressedOutside.current = e.target === e.currentTarget;
      }}
      onClick={(e) => e.target === e.currentTarget && pressedOutside.current && onClose()}
      className="m-auto max-h-[94vh] max-w-[94vw] overflow-hidden rounded-2xl bg-white p-0 text-stone-900 shadow-2xl backdrop:bg-black/75 dark:bg-stone-900 dark:text-stone-100"
    >
      {children}
    </dialog>
  );
}

export function CloseButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label="Cerrar"
      onClick={onClick}
      className="rounded-md px-2 py-1 hover:bg-stone-100 dark:hover:bg-stone-800"
    >
      ✕
    </button>
  );
}
