import type { Folder } from "@/shared/types";
import { Notice } from "@/shared/ui/Notice";
import type { VideoProject } from "../useVideoProject";
import { SettingsPanel } from "./SettingsPanel";

/**
 * La columna de la canción y los ajustes. En la página del álbum se oculta sin desmontarse: así no se
 * pierde de vista una canción a medio subir.
 */
export function SettingsAside({
  folder,
  project,
  hidden,
}: {
  folder: Folder;
  project: VideoProject;
  hidden: boolean;
}) {
  return (
    <aside className="self-start lg:sticky lg:top-5" hidden={hidden}>
      <Settings key={folder.name} folder={folder} project={project} />
    </aside>
  );
}

function Settings({ folder, project }: { folder: Folder; project: VideoProject }) {
  const { config, configError, settings } = project;
  if (configError) {
    return (
      <Notice tone="error">
        No se han podido cargar los ajustes: {configError}{" "}
        <button type="button" className="font-medium underline" onClick={() => void project.retryConfig()}>
          Reintentar
        </button>
      </Notice>
    );
  }
  if (project.status === "missing") {
    return <p className="text-sm text-stone-500">Los ajustes aparecen cuando la carpeta está analizada.</p>;
  }
  if (!project.selection) return null;
  if (!config || !settings) return <p className="text-sm text-stone-500">Cargando los ajustes…</p>;
  return (
    <SettingsPanel
      folder={folder.name}
      config={config}
      settings={settings}
      onChange={project.changeSettings}
      summary={project.summary}
      summaryError={project.summaryError}
      updating={project.updating}
      renderJob={project.renderJob}
      onRender={() => void project.render()}
    />
  );
}
