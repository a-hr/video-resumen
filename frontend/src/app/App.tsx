import { useState } from "react";
import { AlbumPage } from "@/album/AlbumPage";
import { Button } from "@/shared/ui/Button";
import { Notice } from "@/shared/ui/Notice";
import { SettingsAside } from "@/video/settings/SettingsAside";
import { useVideoProject } from "@/video/useVideoProject";
import { VideoPage } from "@/video/VideoPage";
import { AddTripDialog } from "./AddTripDialog";
import { AppHeader } from "./AppHeader";
import { FolderList } from "./FolderList";
import type { Mode } from "./mode";
import { lastFolder, lastMode, rememberFolder, rememberMode } from "./mode";
import { NoFolders } from "./NoFolders";
import { useFolders } from "./useFolders";

export default function App() {
  const [mode, setMode] = useState<Mode>(lastMode);
  const [current, setCurrent] = useState(lastFolder);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { folders, status, error: foldersError, refresh } = useFolders(setError);
  const folder = folders?.find((f) => f.name === current) ?? null;
  const refreshFolders = () => void refresh();
  const project = useVideoProject({ folder, active: mode === "video", refreshFolders, onError: setError });

  function changeMode(m: Mode) {
    setMode(m);
    rememberMode(m);
  }

  function changeFolder(name: string) {
    setCurrent(name);
    rememberFolder(name);
    refreshFolders();
  }

  async function openTrip(name: string) {
    await refresh(); // antes de elegirlo: aún no está en la lista
    setAdding(false);
    setCurrent(name);
    rememberFolder(name);
  }

  return (
    <div className="min-h-screen">
      <AppHeader mode={mode} onMode={changeMode} />
      {adding && <AddTripDialog onAdded={(name) => void openTrip(name)} onClose={() => setAdding(false)} />}

      {error && (
        <div className="mx-auto mt-3 max-w-[1680px] px-4 lg:px-6">
          <Notice tone="error" onClose={() => setError(null)}>
            {error}
          </Notice>
        </div>
      )}

      {!folders?.length ? (
        <main className="mx-auto max-w-[1680px] px-4 py-5 lg:px-6">
          <NoFolders status={status} error={foldersError} onRetry={refresh} onAdd={() => setAdding(true)} />
        </main>
      ) : (
        <div
          className={`mx-auto grid max-w-[1680px] gap-6 px-4 py-5 lg:px-6 ${
            mode === "video"
              ? "lg:grid-cols-[220px_minmax(0,1fr)_380px]"
              : "lg:grid-cols-[200px_minmax(0,1fr)]"
          }`}
        >
          <aside>
            <h2 className="mb-2 px-1 text-xs font-semibold tracking-wide text-stone-500 uppercase">Viajes</h2>
            <FolderList
              folders={folders}
              current={current}
              album={mode === "album"}
              onSelect={changeFolder}
            />
            <Button variant="secondary" className="mt-3 w-full" onClick={() => setAdding(true)}>
              + Añadir viaje
            </Button>
          </aside>
          {!folder ? (
            <main className="min-w-0">
              <p className="mt-10 text-center text-stone-500">Elige un viaje para empezar.</p>
            </main>
          ) : (
            <>
              {mode === "album" ? (
                <main className="min-w-0">
                  <AlbumPage
                    key={`${folder.name}:${folder.title}`}
                    folder={folder}
                    onChanged={refreshFolders}
                    onError={setError}
                  />
                </main>
              ) : (
                <VideoPage folder={folder} project={project} />
              )}
              <SettingsAside folder={folder} project={project} hidden={mode === "album"} />
            </>
          )}
        </div>
      )}
    </div>
  );
}
