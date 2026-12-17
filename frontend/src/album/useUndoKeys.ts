import { useEffect, useEffectEvent } from "react";

type Action = (() => void) | null;

/** ⌘Z o Ctrl+Z deshace; con mayúsculas, o Ctrl+Y, rehace. */
export function useUndoKeys(undo: Action, redo: Action) {
  const onKey = useEffectEvent((e: KeyboardEvent) => {
    const key = e.key.toLowerCase();
    const undoing = (e.metaKey || e.ctrlKey) && key === "z" && !e.shiftKey;
    const redoing = ((e.metaKey || e.ctrlKey) && key === "z" && e.shiftKey) || (e.ctrlKey && key === "y");
    if (!undoing && !redoing) return;
    const t = e.target;
    if (t instanceof HTMLInputElement && t.type === "text") return; // deshacer de lo que se está escribiendo
    if (document.querySelector("dialog[open]")) return; // el libro está tapado: no se vería qué cambia
    e.preventDefault();
    (undoing ? undo : redo)?.();
  });
  useEffect(() => {
    const listen = (e: KeyboardEvent) => onKey(e);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
}
