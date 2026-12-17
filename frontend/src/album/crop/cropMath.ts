import { PLAIN } from "../lib/framing";
import type { Crop, PhotoEl } from "../types";

/** Grados equivalentes entre −180 y 180. */
export const norm = (deg: number) => ((((deg + 180) % 360) + 360) % 360) - 180;

export const degrees = (v: number) => `${(Math.round(v * 10) / 10 || 0).toLocaleString("es-ES")}°`;

/** El encuadre automático (una ventana recta) como punto de partida para retocarlo. */
export function fromWindow({ crop: [x, y, w, h] }: Pick<PhotoEl, "crop">, slot: number, image: number): Crop {
  const widest = Math.min(1, slot / image);
  return { x: x + w / 2, y: y + h / 2, zoom: Math.max(1, widest / w), ...PLAIN };
}
