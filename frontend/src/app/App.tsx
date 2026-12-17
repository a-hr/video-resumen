import { useState } from "react";
import { AlbumPage } from "@/album/AlbumPage";
import { Notice } from "@/shared/ui/Notice";
import { SettingsAside } from "@/video/settings/SettingsAside";
import { useVideoProject } from "@/video/useVideoProject";
import { VideoPage } from "@/video/VideoPage";
import { AppHeader } from "./AppHeader";
import { FolderList } from "./FolderList";
import type { Mode } from "./mode";
import { lastFolder, lastMode, rememberFolder, rememberMode } from "./mode";
import { NoFolders } from "./NoFolders";
import { useFolders } from "./useFolders";

export default function App() {
  const [mode, setMode] = useState<Mode>(lastMode);
  const [current, setCurrent] = useState(lastFolder);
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

  return (
    <div className="min-h-screen">
      <AppHeader mode={mode} onMode={changeMode} />

      {error && (
        <div className="mx-auto mt-3 max-w-[1680px] px-4 lg:px-6">
          <Notice tone="error" onClose={() => setError(null)}>
            {error}
          </Notice>
        </div>
      )}

      {!folders?.length ? (
        <main className="mx-auto max-w-[1680px] px-4 py-5 lg:px-6">
          <NoFolders status={status} error={foldersError} onRetry={refresh} />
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
            <h2 className="mb-2 px-1 text-xs font-semibold tracking-wide text-stone-500 uppercase">
              Carpetas
            </h2>
            <FolderList
              folders={folders}
              current={current}
              album={mode === "album"}
              onSelect={changeFolder}
            />
          </aside>
          {!folder ? (
            <main className="min-w-0">
              <p className="mt-10 text-center text-stone-500">Elige una carpeta para empezar.</p>
            </main>
          ) : (
            <>
              {mode === "album" ? (
                <main className="min-w-0">
                  <AlbumPage
                    key={folder.name}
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
