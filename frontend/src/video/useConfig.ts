import { useCallback, useEffect, useRef, useState } from "react";
import { messageOf, untilReachable } from "@/shared/api/http";
import { videoApi } from "./api";
import type { AppConfig } from "./types";

/** Lo que ofrece la app (plantillas, formatos, duraciones…). Insiste hasta que la API conteste. */
export function useConfig() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const current = useRef<AbortController>(null);

  const load = useCallback(async () => {
    current.current?.abort();
    const { signal } = (current.current = new AbortController());
    try {
      const got = await untilReachable(videoApi.config, { signal });
      if (!signal.aborted) {
        setConfig(got);
        setError(null);
      }
    } catch (e) {
      if (!signal.aborted) setError(messageOf(e));
    }
  }, []);

  useEffect(() => {
    void load();
    return () => current.current?.abort();
  }, [load]);

  return { config, configError: error, retryConfig: load };
}
