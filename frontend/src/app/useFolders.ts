import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { listFolders } from "@/shared/api/folders";
import { messageOf, untilReachable } from "@/shared/api/http";
import type { Folder } from "@/shared/types";

const WORKING_MS = 3000; // con trabajos en marcha, la lista se pone al día sola

/** `waiting`: la API aún no contesta y se sigue intentando. */
export type FoldersStatus = "loading" | "waiting" | "error" | "ready";

/** Los viajes: sus carpetas de fotos. Una vez cargadas, un fallo al refrescar no las borra: va a `onError`. */
export function useFolders(onError: (msg: string) => void) {
  const [folders, setFolders] = useState<Folder[] | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState<{ message: string } | null>(null);
  const current = useRef<AbortController>(null);

  const refresh = useCallback(async () => {
    current.current?.abort();
    const { signal } = (current.current = new AbortController());
    try {
      const list = await untilReachable(listFolders, { signal, onWait: () => setWaiting(true) });
      if (signal.aborted) return;
      setFolders(list);
      setError(null);
    } catch (e) {
      if (signal.aborted) return;
      setError({ message: messageOf(e) });
    }
    setWaiting(false);
  }, []);

  useEffect(() => {
    void refresh();
    return () => current.current?.abort();
  }, [refresh]);

  const loaded = folders !== null;
  const report = useEffectEvent(onError);
  useEffect(() => {
    if (loaded && error) report(error.message);
  }, [loaded, error]);

  useEffect(() => {
    if (!folders?.some((f) => f.job)) return;
    const t = setTimeout(() => void refresh(), WORKING_MS);
    return () => clearTimeout(t);
  }, [folders, refresh]);

  const status: FoldersStatus = loaded ? "ready" : waiting ? "waiting" : error ? "error" : "loading";
  return { folders, status, error: error?.message ?? null, refresh };
}
