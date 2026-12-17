import { useCallback, useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import { isNotFound, messageOf } from "@/shared/api/http";
import { useJob } from "@/shared/api/useJob";
import type { Folder } from "@/shared/types";
import { videoApi } from "./api";
import { fitToConfig, loadSettings, saveSettings } from "./settings";
import type { Override, Selection, Settings, TimelineData, TimelineSummary } from "./types";
import { useConfig } from "./useConfig";

const SETTLE_MS = 450; // los cambios de ajustes seguidos se mandan juntos

/** Lo que se sabe de una carpeta. Va por carpeta: una respuesta tardía nunca se ve bajo otro título. */
type Project = {
  status: "loading" | "ready" | "missing" | "error"; // missing: aún sin analizar
  selection: Selection | null;
  settings: Settings;
  summary: TimelineSummary | null;
  summaryError: string | null;
  timeline: TimelineData | null;
  updating: boolean;
  busyId: string | null;
};

const newProject = (folder: string): Project => ({
  status: "loading",
  selection: null,
  settings: loadSettings(folder),
  summary: null,
  summaryError: null,
  timeline: null,
  updating: false,
  busyId: null,
});

/**
 * El vídeo de la carpeta elegida: selección, ajustes, montaje y trabajos. Vive por encima de la
 * página, así que un vídeo a medio generar y su resultado sobreviven al pasar al álbum y volver.
 */
export function useVideoProject({
  folder,
  active,
  refreshFolders,
  onError,
}: {
  folder: Folder | null;
  active: boolean;
  refreshFolders: () => void;
  onError: (msg: string) => void;
}) {
  const name = folder?.name ?? null;
  const { config, configError, retryConfig } = useConfig();
  const [projects, setProjects] = useState<Record<string, Project>>({});
  const [timelineOpen, setTimelineOpen] = useState(false);

  const project = useMemo(
    () => (name === null ? null : (projects[name] ?? newProject(name))),
    [projects, name],
  );
  const settings = useMemo(
    () => project && (config ? fitToConfig(project.settings, config) : project.settings),
    [project, config],
  );
  const ready = project?.selection != null;

  const update = useCallback(
    (at: string, change: Partial<Project> | ((p: Project) => Partial<Project>)) =>
      setProjects((all) => {
        const before = all[at] ?? newProject(at);
        return { ...all, [at]: { ...before, ...(typeof change === "function" ? change(before) : change) } };
      }),
    [],
  );

  // De varias peticiones seguidas sobre la misma carpeta, solo vale la respuesta de la última
  const turns = useRef(new Map<string, number>());
  const takeTurn = useCallback((at: string) => {
    const turn = (turns.current.get(at) ?? 0) + 1;
    turns.current.set(at, turn);
    return () => turns.current.get(at) === turn;
  }, []);

  const fail = useEffectEvent((e: unknown) => onError(messageOf(e)));

  function loadSelection(at: string) {
    const isLatest = takeTurn(at);
    videoApi.selection(at).then(
      (selection) => {
        if (isLatest()) update(at, { selection, status: "ready", updating: false });
      },
      (e) => {
        if (!isLatest()) return;
        if (isNotFound(e)) {
          update(at, { selection: null, summary: null, status: "missing", updating: false });
        } else {
          update(at, (p) => ({ status: p.selection ? "ready" : "error", updating: false }));
          onError(messageOf(e));
        }
      },
    );
  }

  /** Lo mismo, sin dejar en pantalla el «aún no está analizada» o el error de antes mientras llega. */
  function reload(at: string) {
    update(at, (p) => (p.selection ? {} : { status: "loading" }));
    loadSelection(at);
  }

  /** Cambios que rehacen el montaje: la selección depende de cuántos planos pide la canción. */
  async function recompute(
    at: string,
    call: () => Promise<{ selection: Selection; timeline: TimelineSummary | null }>,
  ) {
    const isLatest = takeTurn(at);
    update(at, { updating: true, summaryError: null });
    try {
      const { selection, timeline } = await call();
      if (!isLatest()) return;
      update(at, { selection, status: "ready", updating: false, ...(timeline && { summary: timeline }) });
    } catch (e) {
      if (isLatest()) {
        update(at, { updating: false, summaryError: messageOf(e) });
        loadSelection(at); // a medias, el servidor puede haber guardado ya parte del cambio
      }
      throw e;
    }
  }

  const analysis = useJob("analyze", name, folder?.job ?? null, (status) => {
    refreshFolders();
    if (status === "done" && name !== null) reload(name);
  });
  const video = useJob("render", name, folder?.job ?? null, refreshFolders);

  // Al elegir carpeta y al volver del álbum, que puede haberla analizado
  const load = useEffectEvent(loadSelection);
  useEffect(() => {
    if (active && name !== null) load(name);
  }, [active, name]);

  // Canción, ajustes o análisis cambian → timeline, N y selección nuevos
  const recalculate = useEffectEvent((at: string) => {
    // El fallo ya se enseña junto al montaje (summaryError)
    if (settings) recompute(at, () => videoApi.timeline(at, settings)).catch(() => undefined);
  });
  const settingsKey = JSON.stringify(settings);
  const hasSong = !!settings?.music;
  const analyzed = analysis.job?.status === "done" ? analysis.job.id : null;
  useEffect(() => {
    if (!active || name === null || !ready || !hasSong) return;
    const t = setTimeout(() => recalculate(name), SETTLE_MS);
    return () => clearTimeout(t);
  }, [active, name, ready, hasSong, settingsKey, analyzed]);

  // La vista de depuración, al día con cada montaje y con cada vídeo hecho
  const summary = project?.summary ?? null;
  const rendered = video.job?.status === "done" ? video.job.id : null;
  useEffect(() => {
    if (!timelineOpen || name === null || !summary) return;
    let alive = true;
    videoApi.timelineData(name).then(
      (timeline) => alive && update(name, { timeline }),
      (e) => alive && fail(e),
    );
    return () => {
      alive = false;
    };
  }, [timelineOpen, name, summary, rendered, update]);

  const stored = name === null ? null : projects[name]?.settings;
  useEffect(() => {
    if (name !== null && stored) saveSettings(name, stored);
  }, [name, stored]);

  function changeSettings(change: Partial<Settings>) {
    if (name !== null) update(name, (p) => ({ settings: { ...p.settings, ...change } }));
  }

  async function override(id: string, state: Override) {
    if (name === null || !settings) return;
    update(name, { busyId: id });
    try {
      await recompute(name, () => videoApi.override(name, id, state, settings));
    } catch (e) {
      onError(messageOf(e));
    } finally {
      update(name, (p) => ({ busyId: p.busyId === id ? null : p.busyId }));
    }
  }

  async function analyze() {
    if (name === null) return;
    try {
      analysis.start(await videoApi.analyze(name));
      refreshFolders();
    } catch (e) {
      onError(messageOf(e));
    }
  }

  async function render() {
    if (name === null || !settings) return;
    try {
      video.start(await videoApi.render(name, settings));
      refreshFolders();
    } catch (e) {
      onError(messageOf(e));
    }
  }

  return {
    config,
    configError,
    retryConfig,
    status: project?.status ?? "loading",
    selection: project?.selection ?? null,
    settings,
    summary,
    summaryError: project?.summaryError ?? null,
    updating: project?.updating ?? false,
    busyId: project?.busyId ?? null,
    timeline: project?.timeline ?? null,
    timelineOpen,
    setTimelineOpen,
    analyzeJob: analysis.job,
    renderJob: video.job,
    reload: () => {
      if (name !== null) reload(name);
    },
    changeSettings,
    override,
    analyze,
    render,
  };
}

export type VideoProject = ReturnType<typeof useVideoProject>;
