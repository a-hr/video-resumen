import { useEffect, useRef, useState } from "react";
import { messageOf } from "@/shared/api/http";
import { fmtTime } from "@/shared/lib/format";
import { inputClass } from "@/shared/ui/Field";
import { Segmented } from "@/shared/ui/Segmented";
import { Spinner } from "@/shared/ui/Spinner";
import { uploadSong, videoApi } from "../api";
import type { AppConfig, Library, Track } from "../types";

export function SongPicker({
  config,
  value,
  onChange,
}: {
  config: AppConfig;
  value: string | null;
  onChange: (id: string | null) => void;
}) {
  const [source, setSource] = useState<"upload" | "local">(value?.startsWith("local:") ? "local" : "upload");
  const [library, setLibrary] = useState<Library>({ local: [], uploads: [] });
  const [libraryError, setLibraryError] = useState<string | null>(null);
  const [upload, setUpload] = useState<{ name: string; progress: number } | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  // Lo que se sabe de una canción (`id`), que puede no ser ya la elegida
  const [info, setInfo] = useState<{ id: string; track?: Track; error?: string } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    videoApi.music().then(setLibrary, (e) => setLibraryError(messageOf(e)));
  }, []);

  const track = info?.id === value ? info?.track : undefined;
  const infoError = info?.id === value ? info?.error : undefined;
  const known = track !== undefined;
  useEffect(() => {
    if (!value || known) return;
    let alive = true;
    videoApi.musicInfo(value).then(
      (got) => alive && setInfo({ id: value, track: got }),
      (e) => alive && setInfo({ id: value, error: messageOf(e) }),
    );
    return () => {
      alive = false;
    };
  }, [value, known]);

  async function onFile(file: File | undefined) {
    if (!file) return;
    setUploadError(null);
    setUpload({ name: file.name, progress: 0 });
    try {
      const song = await uploadSong(file, (progress) => setUpload({ name: file.name, progress }));
      setLibrary((lib) => ({ ...lib, uploads: [...lib.uploads.filter((u) => u.id !== song.id), song] }));
      setInfo({ id: song.id, track: song });
      onChange(song.id);
    } catch (e) {
      setUploadError(messageOf(e));
    } finally {
      setUpload(null);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  const errors = new Set([libraryError, uploadError, infoError].filter((e) => e != null));

  return (
    <div className="space-y-3">
      {config.dev_local_music && (
        <Segmented
          label="Origen de la canción"
          value={source}
          onChange={setSource}
          options={[
            { value: "upload", label: "Subir la mía" },
            { value: "local", label: "De la carpeta music/" },
          ]}
        />
      )}

      {source === "upload" || !config.dev_local_music ? (
        <div>
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void onFile(e.dataTransfer.files[0]);
            }}
            className="rounded-xl border-2 border-dashed border-stone-300 p-4 text-center dark:border-stone-700"
          >
            {upload ? (
              <div className="text-sm">
                <div className="mb-2 flex items-center justify-center gap-2">
                  <Spinner /> {upload.progress < 1 ? `Subiendo ${upload.name}…` : "Analizando el ritmo…"}
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-stone-200 dark:bg-stone-800">
                  <div
                    className="h-full bg-accent transition-all"
                    style={{ width: `${upload.progress * 100}%` }}
                  />
                </div>
              </div>
            ) : (
              <>
                <p className="text-sm">Arrastra aquí tu canción o</p>
                <label className="mt-1 inline-block cursor-pointer text-sm font-medium text-accent hover:underline">
                  elige un fichero
                  <input
                    ref={inputRef}
                    type="file"
                    accept=".mp3,.m4a,.aac,.wav,audio/mpeg,audio/mp4,audio/aac,audio/wav"
                    className="sr-only"
                    onChange={(e) => void onFile(e.target.files?.[0])}
                  />
                </label>
                <p className="mt-1 text-xs text-stone-500">
                  MP3, M4A/AAC o WAV · mínimo {config.min_duration_s} s · hasta {config.max_upload_mb} MB
                </p>
              </>
            )}
          </div>
          <p className="mt-2 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
            ⚖️ Sube solo música sobre la que tengas derechos. La canción se queda en tu ordenador y solo se
            usa para este montaje.
          </p>
          {library.uploads.length > 0 && (
            <select
              className={`${inputClass} mt-2`}
              aria-label="Canciones subidas"
              value={value?.startsWith("upload:") ? value : ""}
              onChange={(e) => onChange(e.target.value || null)}
            >
              <option value="">Canciones que ya subiste…</option>
              {library.uploads.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title} · {fmtTime(t.duration)}
                </option>
              ))}
            </select>
          )}
        </div>
      ) : (
        <select
          className={inputClass}
          aria-label="Canciones de music/"
          value={value?.startsWith("local:") ? value : ""}
          onChange={(e) => onChange(e.target.value || null)}
        >
          <option value="">Elige una canción…</option>
          {library.local.map((t) => (
            <option key={t.id} value={t.id}>
              {t.title} · {fmtTime(t.duration)}
            </option>
          ))}
        </select>
      )}

      {[...errors].map((e) => (
        <p key={e} role="alert" className="text-sm text-red-600">
          {e}
        </p>
      ))}

      {value && (
        <div className="rounded-xl bg-stone-100 p-3 dark:bg-stone-900">
          <div className="mb-2 flex items-baseline justify-between gap-2 text-sm">
            <span className="truncate font-medium">{track?.title ?? "…"}</span>
            <span className="shrink-0 text-xs tabular-nums text-stone-500">
              {track
                ? `${fmtTime(track.duration)}${track.tempo ? ` · ${Math.round(track.tempo)} BPM` : ""}`
                : !infoError && <Spinner />}
            </span>
          </div>
          <audio controls preload="none" src={videoApi.audioUrl(value)} className="h-9 w-full" />
        </div>
      )}
    </div>
  );
}
