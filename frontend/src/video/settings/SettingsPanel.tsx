import type { Job } from "@/shared/types";
import { Button } from "@/shared/ui/Button";
import { Field, FieldGroup, inputClass } from "@/shared/ui/Field";
import { JobProgress } from "@/shared/ui/JobProgress";
import { Segmented } from "@/shared/ui/Segmented";
import { Spinner } from "@/shared/ui/Spinner";
import type { AppConfig, Settings, TimelineSummary } from "../types";
import { MontageSummary } from "./MontageSummary";
import { RenderResult } from "./RenderResult";
import { SongPicker } from "./SongPicker";

const FORMATS: Record<string, string> = { vertical: "Vertical", horizontal: "Horizontal" };
const durationLabel = (d: string) => (d === "full" ? "Entera" : `${d} s`);

export function SettingsPanel({
  folder,
  config,
  settings,
  onChange,
  summary,
  summaryError,
  updating,
  renderJob,
  onRender,
}: {
  folder: string;
  config: AppConfig;
  settings: Settings;
  onChange: (patch: Partial<Settings>) => void;
  summary: TimelineSummary | null;
  summaryError: string | null;
  updating: boolean;
  renderJob: Job | null;
  onRender: () => void;
}) {
  const template = config.templates.find((t) => t.id === settings.template);
  const isBirthday = template?.title?.includes("{nombre}");
  const autoTitle = template?.title === "auto";
  const titleHint = (template?.title ?? "Sin título").replace("{nombre}", settings.name || "…");
  const rendering = renderJob?.status === "running";
  const rendered = renderJob?.status === "done";

  return (
    <div className="space-y-5">
      <FieldGroup label="Canción">
        <SongPicker config={config} value={settings.music} onChange={(music) => onChange({ music })} />
      </FieldGroup>

      <FieldGroup label="Duración">
        <Segmented
          label="Duración"
          value={settings.duration}
          onChange={(duration) => onChange({ duration })}
          options={config.durations.map((d) => ({ value: d, label: durationLabel(d) }))}
        />
      </FieldGroup>

      <div className="grid grid-cols-2 gap-3">
        <FieldGroup label="Formato">
          <Segmented
            label="Formato"
            value={settings.format}
            onChange={(format) => onChange({ format })}
            options={config.formats.map((f) => ({ value: f, label: FORMATS[f] ?? f }))}
          />
        </FieldGroup>
        <Field label="Plantilla">
          <select
            className={inputClass}
            value={settings.template}
            onChange={(e) => onChange({ template: e.target.value })}
          >
            {config.templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.label}
              </option>
            ))}
          </select>
        </Field>
      </div>

      <details
        className="group rounded-xl bg-white ring-1 ring-stone-200 dark:bg-stone-900 dark:ring-stone-800"
        open
      >
        <summary className="cursor-pointer px-3.5 py-2.5 text-sm font-medium select-none">Textos</summary>
        <div className="space-y-3 px-3.5 pb-3.5">
          {isBirthday && (
            <Field label="Nombre">
              <input
                className={inputClass}
                value={settings.name}
                placeholder="Ana"
                onChange={(e) => onChange({ name: e.target.value })}
              />
            </Field>
          )}
          <Field label="Título" hint={autoTitle ? "Vacío: el nombre del viaje y sus fechas" : undefined}>
            <input
              className={inputClass}
              value={settings.title}
              placeholder={autoTitle ? "Automático" : titleHint}
              onChange={(e) => onChange({ title: e.target.value })}
            />
          </Field>
          <Field label="Subtítulo">
            <input
              className={inputClass}
              value={settings.subtitle}
              placeholder={autoTitle ? "Fechas automáticas" : "Opcional"}
              onChange={(e) => onChange({ subtitle: e.target.value })}
            />
          </Field>
          <Field label="Texto final">
            <input
              className={inputClass}
              value={settings.outro}
              placeholder={template?.outro ?? "Opcional"}
              onChange={(e) => onChange({ outro: e.target.value })}
            />
          </Field>
        </div>
      </details>

      <MontageSummary hasSong={!!settings.music} summary={summary} error={summaryError} updating={updating} />

      <Button
        className="w-full py-2.5"
        disabled={!settings.music || rendering || updating}
        onClick={onRender}
      >
        {rendering ? <Spinner /> : "🎬"} {rendered ? "Volver a generar" : "Generar vídeo"}
      </Button>

      {renderJob && !rendered && <JobProgress job={renderJob} label="Generando el vídeo" />}
      {renderJob && rendered && (
        <RenderResult folder={folder} job={renderJob} wide={settings.format === "horizontal"} />
      )}
    </div>
  );
}
