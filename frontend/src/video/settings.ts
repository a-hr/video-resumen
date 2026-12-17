import { readStoredJson, writeStored } from "@/shared/lib/storage";
import type { AppConfig, Settings } from "./types";

const DEFAULT_SETTINGS: Settings = {
  music: null,
  duration: "60",
  template: "vacaciones",
  format: "vertical",
  title: "",
  subtitle: "",
  name: "",
  outro: "",
};

const key = (folder: string) => `settings:${folder}`;

export function loadSettings(folder: string): Settings {
  const stored = readStoredJson(key(folder));
  return { ...DEFAULT_SETTINGS, ...(stored as Partial<Settings> | null) };
}

export const saveSettings = (folder: string, settings: Settings) =>
  writeStored(key(folder), JSON.stringify(settings));

/** Lo guardado puede ser de otra configuración: lo que ya no exista pasa a la primera opción que haya. */
export function fitToConfig(settings: Settings, config: AppConfig): Settings {
  const fit = (value: string, options: string[]) => (options.includes(value) ? value : (options[0] ?? value));
  return {
    ...settings,
    duration: fit(settings.duration, config.durations),
    format: fit(settings.format, config.formats),
    template: fit(
      settings.template,
      config.templates.map((t) => t.id),
    ),
  };
}
