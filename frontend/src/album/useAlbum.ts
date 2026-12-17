import { useCallback, useEffect, useRef, useState } from "react";
import { isNotFound, messageOf } from "@/shared/api/http";
import { useJob } from "@/shared/api/useJob";
import type { Folder } from "@/shared/types";
import type { ExportOptions } from "./api";
import { albumApi } from "./api";
import type { AlbumState, Edits, Op } from "./types";

const MAX_UNDO = 100;

/**
 * El álbum de una carpeta. Cada edición devuelve el estado entero con el libro ya rehecho; deshacer
 * es volver a poner el documento de ediciones anterior. `onChanged` avisa de que la carpeta tiene un
 * trabajo nuevo o uno que ha terminado.
 */
export function useAlbum(
  { name: folder, job: running }: Folder,
  { onChanged, onError }: { onChanged: () => void; onError: (msg: string) => void },
) {
  const [state, setState] = useState<AlbumState | null>(null);
  const [missing, setMissing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [past, setPast] = useState<Edits[]>([]);
  const [future, setFuture] = useState<Edits[]>([]);
  const chain = useRef<Promise<unknown>>(Promise.resolve());
  const latest = useRef<AlbumState | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const accept = useCallback((s: AlbumState) => {
    latest.current = s;
    if (alive.current) setState(s);
  }, []);

  /** Todo va en fila: cada edición parte del libro que dejó la anterior. */
  const inOrder = useCallback(<T>(work: () => Promise<T>): Promise<T> => {
    const next = chain.current.then(work, work);
    chain.current = next.catch(() => undefined);
    return next;
  }, []);

  const load = useCallback(
    () =>
      inOrder(() => albumApi.get(folder)).then(
        (s) => {
          accept(s);
          setMissing(false);
          setLoadError(null);
        },
        (e) => {
          if (!alive.current) return;
          setMissing(isNotFound(e));
          setLoadError(isNotFound(e) ? null : messageOf(e));
          if (latest.current) onError(messageOf(e)); // el libro que se ve tapa los avisos de la página
        },
      ),
    [folder, accept, inOrder, onError],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const building = useJob("album", folder, running, (status) => {
    onChanged();
    if (status !== "done") return;
    setPast([]);
    setFuture([]);
    setMissing(false);
    void load();
  });
  const exporting = useJob("pdf", folder, running, (status) => {
    onChanged();
    if (status === "done") void load();
  });

  async function build() {
    try {
      building.start(await albumApi.build(folder));
      onChanged();
    } catch (e) {
      onError(messageOf(e));
    }
  }

  async function exportPdf(options: ExportOptions) {
    try {
      // Detrás de las ediciones en marcha: el PDF sale del libro que se está viendo
      exporting.start(await inOrder(() => albumApi.exportPdf(folder, options)));
      onChanged();
    } catch (e) {
      onError(messageOf(e));
    }
  }

  /** Aplica una edición; devuelve si ha salido bien. */
  const apply = useCallback(
    (work: () => Promise<void>) =>
      inOrder(async () => {
        if (alive.current) setBusy(true);
        try {
          await work();
          return true;
        } catch (e) {
          if (alive.current) onError(messageOf(e));
          return false;
        } finally {
          if (alive.current) setBusy(false);
        }
      }),
    [inOrder, onError],
  );

  const edit = useCallback(
    (...ops: Op[]) =>
      apply(async () => {
        const before = latest.current!.edits;
        const s = await albumApi.edit(folder, ops);
        accept(s);
        if (JSON.stringify(s.edits) !== JSON.stringify(before)) {
          setPast((p) => [...p.slice(1 - MAX_UNDO), before]);
          setFuture([]);
        }
      }),
    [folder, apply, accept],
  );

  async function travel(from: Edits[], setFrom: typeof setPast, setTo: typeof setPast) {
    const target = from.at(-1);
    if (!target) return;
    setFrom((f) => f.slice(0, -1));
    const ok = await apply(async () => {
      const now = latest.current!.edits;
      accept(await albumApi.putEdits(folder, target));
      setTo((t) => [...t, now]);
    });
    if (!ok) setFrom((f) => [...f, target]);
  }

  return {
    state,
    missing,
    loadError,
    load,
    busy,
    job: building.job,
    build,
    exportJob: exporting.job,
    exportPdf,
    edit,
    undo: past.length && !busy ? () => void travel(past, setPast, setFuture) : null,
    redo: future.length && !busy ? () => void travel(future, setFuture, setPast) : null,
  };
}

export type AlbumHandle = ReturnType<typeof useAlbum>;
export type EditFn = AlbumHandle["edit"];
