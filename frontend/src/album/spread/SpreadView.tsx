import type { ReactNode } from "react";
import { memo } from "react";
import { photosOf } from "../lib/model";
import type { AlbumDoc, Spread } from "../types";
import { mm } from "./geometry";
import { RouteMap } from "./RouteMap";
import type { SpreadActions } from "./SpreadPhoto";
import { SpreadPhoto } from "./SpreadPhoto";
import { SpreadText } from "./SpreadText";

/** Un pliego a escala (variable CSS --mm: px por mm), recortado al corte, como se verá el libro. */
export const SpreadView = memo(function SpreadView({
  spread,
  album,
  small = false,
  actions,
}: {
  spread: Pick<Spread, "pages" | "elements">;
  album: AlbumDoc;
  small?: boolean;
  actions?: SpreadActions;
}) {
  const { width_mm: W, height_mm: H, dpi_min } = album.format;
  const variable = new Set(album.style.fonts.filter((f) => f.variable).map((f) => f.key));
  const across = photosOf(spread).filter((e) => e.pages.length > 1);
  const page = (n: number | null, dx: number): ReactNode => (
    <div
      className="pointer-events-none absolute top-0 h-full overflow-hidden"
      style={{ left: mm(dx), width: mm(W) }}
    >
      {n !== null && (
        <div className="absolute inset-0">
          {spread.elements
            .filter((e) => e.pages.length === 1 && e.pages[0] === n)
            .map((e) =>
              e.type === "photo" ? (
                <SpreadPhoto key={e.id} el={e} dx={dx} small={small} actions={actions} dpiMin={dpi_min} />
              ) : e.type === "text" ? (
                <SpreadText key={e.id} el={e} dx={dx} variable={variable} />
              ) : (
                <RouteMap key={e.id} el={e} dx={dx} album={album} />
              ),
            )}
        </div>
      )}
    </div>
  );
  return (
    <div className="relative overflow-hidden" style={{ width: mm(2 * W), height: mm(H) }}>
      {spread.pages.map(
        (n, k) =>
          n !== null && (
            <div
              key={k}
              className="absolute top-0 h-full shadow-[0_1px_3px_rgba(0,0,0,.18)]"
              style={{ left: mm(k * W), width: mm(W), background: album.style.paper }}
            />
          ),
      )}
      {across.map((e) => (
        <SpreadPhoto key={e.id} el={e} dx={0} small={small} actions={actions} dpiMin={dpi_min} />
      ))}
      {page(spread.pages[0], 0)}
      {page(spread.pages[1], W)}
      {spread.pages[0] !== null && spread.pages[1] !== null && (
        <div
          className="pointer-events-none absolute top-0 h-full w-[3%] -translate-x-1/2"
          style={{
            left: mm(W),
            background:
              "linear-gradient(90deg,transparent,rgba(0,0,0,.10) 49%,rgba(0,0,0,.16) 50%,rgba(0,0,0,.08) 51%,transparent)",
          }}
        />
      )}
    </div>
  );
});
