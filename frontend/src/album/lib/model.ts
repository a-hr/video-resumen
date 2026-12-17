import type { PhotoEl, Role, Spread } from "../types";

export const ROLE_LABEL: Record<Role, string> = {
  cover: "Portada",
  hero: "Apertura",
  closer: "Cierre",
  body: "En el álbum",
};

export const photosOf = (s: Pick<Spread, "elements">) =>
  s.elements.filter((e): e is PhotoEl => e.type === "photo");

// Así empieza el único aviso leve que escribe la maqueta del servidor (`layout/elements.py`). Los avisos llegan
// como texto, sin nivel: si allí cambia la frase, hay que cambiarla aquí.
const MINOR_WARNING = "Resolución justa";

export const seriousWarnings = (photo: PhotoEl) => photo.warnings.filter((w) => !w.startsWith(MINOR_WARNING));
