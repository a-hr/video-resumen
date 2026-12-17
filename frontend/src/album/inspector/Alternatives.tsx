import type { CSSProperties } from "react";
import { useEffect, useEffectEvent, useState } from "react";
import { messageOf } from "@/shared/api/http";
import { Spinner } from "@/shared/ui/Spinner";
import { albumApi } from "../api";
import { Section } from "../components/Section";
import { photosOf } from "../lib/model";
import { SpreadView } from "../spread/SpreadView";
import type { AlbumState, Alternative, PhotoEl, Spread } from "../types";
import type { EditFn } from "../useAlbum";

const MINI = 0.235; // px por mm de las miniaturas de pliego (dos por fila)

/** «Otra maqueta»: las demás composiciones de las fotos de un pliego. */
export function Alternatives({
  state,
  spread,
  busy,
  edit,
}: {
  state: AlbumState;
  spread: Spread;
  busy: boolean;
  edit: EditFn;
}) {
  const photos = photosOf(spread);
  // Con el estilo y los recortes a mano dentro: si cambian, las miniaturas también
  const crops = photos.map((e) => e.crop_manual && (e.quad ?? e.crop)).filter(Boolean);
  const key = JSON.stringify([state.folder, state.style, photos.map((e) => e.photo_id).sort(), crops]);
  const [got, setGot] = useState<{ key: string; list?: Alternative[]; error?: string } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const ask = useEffectEvent(() =>
    albumApi.alternatives(
      state.folder,
      photos.map((e) => e.photo_id),
    ),
  );
  useEffect(() => {
    let live = true;
    ask().then(
      (list) => live && setGot({ key, list }),
      (e) => live && setGot({ key, error: messageOf(e) }),
    );
    return () => {
      live = false;
    };
  }, [key, attempt]);

  const now = JSON.stringify([spread.templates, pagesOf(spread)]);
  const { list, error } = got?.key === key ? got : {};
  const retry = () => {
    setGot(null);
    setAttempt(attempt + 1);
  };
  return (
    <Section title="Otra maqueta">
      {error ? (
        <p role="alert" className="text-sm text-warn">
          {error}{" "}
          <button type="button" className="text-accent hover:underline" onClick={retry}>
            Reintentar
          </button>
        </p>
      ) : !list ? (
        <Spinner />
      ) : list.length < 2 ? (
        <p className="text-sm text-stone-500">Estas fotos no tienen otra composición buena.</p>
      ) : (
        <div className="grid grid-cols-2 gap-2.5" style={{ "--mm": `${MINI}px` } as CSSProperties}>
          {list.map((a, k) => {
            const current = JSON.stringify([a.templates, a.pages]) === now;
            return (
              <button
                key={k}
                type="button"
                aria-label={`Maqueta ${k + 1}${current ? " (la actual)" : ""}`}
                aria-pressed={current}
                disabled={busy || current}
                onClick={() => {
                  const layout = { templates: a.templates, pages: a.pages };
                  void edit({ op: "arrange", spread: spread.index, layout });
                }}
                className={`rounded-sm ${
                  current
                    ? "ring-3 ring-accent"
                    : "ring-1 ring-stone-300 hover:ring-2 hover:ring-accent dark:ring-stone-700"
                }`}
              >
                <SpreadView
                  small
                  spread={{ pages: spread.pages, elements: onPages(a, spread) }}
                  album={state.album}
                />
              </button>
            );
          })}
        </div>
      )}
    </Section>
  );
}

/** Las alternativas vienen colocadas en un pliego de referencia (páginas 2 y 3). */
function onPages(a: Alternative, spread: Spread): PhotoEl[] {
  return a.photos.map((e) => ({ ...e, pages: e.pages.flatMap((p) => spread.pages[p - 2] ?? []) }));
}

function pagesOf(spread: Spread): string[][] {
  const photos = photosOf(spread);
  if (spread.templates.length === 1) return [photos.map((e) => e.photo_id)];
  return spread.pages.map((p) => photos.filter((e) => e.pages[0] === p).map((e) => e.photo_id));
}
