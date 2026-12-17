import type { Folder } from "../types";
import { del, post, request } from "./http";

export const listFolders = () => request<Folder[]>("/api/folders");

/** La carpeta elegida. Para añadirla se manda `code`, no la ruta: la API solo acepta la que se ha elegido. */
export type ChosenFolder = {
  code: string;
  folder: string;
  path: string;
  photos: number;
  trip: string | null; // cómo sale ya en la lista, si está en ella
};

type Choice = { status: "open" } | { status: "cancelled" } | ({ status: "chosen" } & ChosenFolder);

const CHOICE = "/api/trips/folder-choice";
const ASK_MS = 400;

/**
 * Abre en el ordenador la ventana para elegir carpeta y espera. `null` si se cancela, en ella o con
 * `signal`, que además la cierra.
 */
export async function chooseFolder(signal: AbortSignal): Promise<ChosenFolder | null> {
  const { code } = await post<{ code: string }>(CHOICE);
  while (!signal.aborted) {
    const choice = await request<Choice>(`${CHOICE}/${code}`);
    if (signal.aborted) break;
    if (choice.status === "chosen") return choice;
    if (choice.status === "cancelled") return null;
    await new Promise((resolve) => setTimeout(resolve, ASK_MS));
  }
  await del(`${CHOICE}/${code}`).catch(() => undefined);
  return null;
}

/** Añade el viaje, o le cambia el nombre. Devuelve su `name` en la lista de carpetas. */
export const addTrip = (code: string, name: string) => post<{ name: string }>("/api/trips", { code, name });
