import type { AlbumDoc } from "../types";

/** Las fuentes del libro, para que los textos se vean como se imprimirán. */
export function AlbumFonts({ album }: { album: AlbumDoc }) {
  const css = album.style.fonts
    .map(
      (f) =>
        `@font-face{font-family:"album-${f.key}";src:url("${f.url}");${f.variable ? "font-weight:300 700;" : ""}font-display:block;}`,
    )
    .join("\n");
  return <style>{css}</style>;
}
