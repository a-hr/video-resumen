import { useCallback, useEffect, useRef, useState } from "react";
import type { AlbumItem, Op } from "../types";
import type { EditFn } from "../useAlbum";

const DELAY_MS = 600; // los toques seguidos se mandan juntos

/**
 * Poner y quitar fotos del álbum con respuesta inmediata: cada toque se ve al momento (`isIn`) y se
 * manda un poco después, junto con los demás. `flush` manda ya lo que haya.
 */
export function usePendingToggles(edit: EditFn) {
  const [pending, setPending] = useState<Map<string, boolean>>(new Map());
  const queue = useRef(new Map<string, boolean>());
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const flush = useCallback(async () => {
    clearTimeout(timer.current);
    const batch = [...queue.current];
    queue.current.clear();
    if (!batch.length) return;
    const ops: Op[] = [true, false]
      .map((value) => ({
        op: "include" as const,
        ids: batch.filter(([, v]) => v === value).map(([id]) => id),
        value,
      }))
      .filter((op) => op.ids.length > 0);
    await edit(...ops);
    // Ya están en el libro (o han fallado), salvo las que se han vuelto a tocar mientras tanto
    const settled = batch.filter(([id]) => !queue.current.has(id));
    setPending((p) => {
      const left = new Map(p);
      for (const [id, value] of settled) if (left.get(id) === value) left.delete(id);
      return left;
    });
  }, [edit]);

  // Al salir de la pantalla, lo que quede por mandar se manda
  useEffect(() => () => void flush(), [flush]);

  const isIn = useCallback(
    (it: AlbumItem) => pending.get(it.id) ?? (it.role !== null || it.chosen),
    [pending],
  );

  const set = useCallback(
    (items: AlbumItem[], value: boolean) => {
      for (const it of items) queue.current.set(it.id, value);
      setPending((p) => new Map([...p, ...items.map((it) => [it.id, value] as const)]));
      clearTimeout(timer.current);
      timer.current = setTimeout(() => void flush(), DELAY_MS);
    },
    [flush],
  );

  return { isIn, set, flush };
}
