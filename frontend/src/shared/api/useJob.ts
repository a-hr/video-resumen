import { useEffect, useEffectEvent, useState } from "react";
import type { Job } from "../types";
import { isNotFound, request } from "./http";

const POLL_MS = 1500;

/**
 * Sigue un trabajo hasta que termina: por SSE y, si la conexión se corta, preguntando cada poco.
 * `onChange` recibe lo que cambia. Devuelve cómo dejar de seguirlo.
 */
export function followJob(id: string, onChange: (change: Partial<Job>) => void): () => void {
  let following = true;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const events = new EventSource(`/api/jobs/${id}/events`);
  const stop = () => {
    following = false;
    events.close();
    clearTimeout(timer);
  };
  const report = (change: Partial<Job>) => {
    if (!following) return;
    if (change.status && change.status !== "running") stop();
    onChange(change);
  };
  const poll = async () => {
    try {
      report(await request<Job>(`/api/jobs/${id}`));
    } catch (e) {
      // La API guarda los trabajos en memoria: si no lo conoce, es que se ha reiniciado
      if (isNotFound(e))
        report({ status: "error", error: "El trabajo se ha interrumpido. Vuelve a lanzarlo." });
      else report({ stage: "", detail: "sin conexión con la app, reintentando…" });
    }
    if (following) timer = setTimeout(() => void poll(), POLL_MS);
  };
  events.onmessage = (e: MessageEvent<string>) => report(JSON.parse(e.data) as Job);
  events.onerror = () => {
    events.close();
    void poll();
  };
  return stop;
}

/**
 * El trabajo de un tipo en la carpeta actual: el que ya estaba en marcha (`running`) o el que se
 * lance con `start`. Se recuerda el último de cada carpeta, también cuando ha terminado.
 */
export function useJob(
  kind: Job["kind"],
  folder: string | null,
  running: Job | null,
  onEnd: (status: Job["status"]) => void,
) {
  const [jobs, setJobs] = useState<Record<string, Job>>({});
  const job = (folder !== null && jobs[folder]) || null;
  const ended = useEffectEvent(onEnd);

  const [adopted, setAdopted] = useState<string | null>(null);
  if (running && running.kind === kind && running.id !== adopted) {
    setAdopted(running.id);
    if (jobs[running.folder]?.id !== running.id) setJobs({ ...jobs, [running.folder]: running });
  }

  const active = job?.status === "running" ? job.id : null;
  useEffect(() => {
    if (!active || folder === null) return;
    return followJob(active, (change) => {
      setJobs((all) =>
        all[folder]?.id === active ? { ...all, [folder]: { ...all[folder], ...change } } : all,
      );
      if (change.status && change.status !== "running") ended(change.status);
    });
  }, [active, folder]);

  const start = (started: Job) => {
    setJobs((all) => ({ ...all, [started.folder]: started }));
    if (started.status !== "running") onEnd(started.status);
  };
  return { job, start };
}
