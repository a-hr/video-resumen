import { expect, it } from "vitest";
import { fitToConfig, loadSettings } from "./settings";
import type { AppConfig } from "./types";

const config: AppConfig = {
  templates: [
    { id: "viaje", label: "Viaje", title: "auto", outro: null },
    { id: "vacaciones", label: "Vacaciones", title: "auto", outro: null },
  ],
  formats: ["square", "vertical"],
  durations: ["15", "60"],
  dev_local_music: false,
  max_upload_mb: 50,
  min_duration_s: 15,
};
const settings = loadSettings("sin nada guardado");

it("respeta lo que la configuración ofrece", () => {
  expect(fitToConfig(settings, config)).toEqual(settings);
});

it("lo que ya no existe pasa a la primera opción", () => {
  const old = { ...settings, duration: "90", format: "horizontal", template: "boda", title: "Lisboa" };
  expect(fitToConfig(old, config)).toMatchObject({
    duration: "15",
    format: "square",
    template: "viaje",
    title: "Lisboa",
  });
});
