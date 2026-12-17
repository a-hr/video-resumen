import { InlineText } from "../components/InlineText";
import { Section } from "../components/Section";
import type { EditableText } from "../types";
import type { EditFn } from "../useAlbum";

const TEXT_LABEL: Record<EditableText["kind"], string> = {
  title: "Título del álbum",
  dates: "Fechas",
  chapter: "Capítulo",
  scene: "Rótulo",
  caption: "Pie",
};

export function TextsSection({ texts, edit }: { texts: EditableText[]; edit: EditFn }) {
  if (!texts.length) return null;
  return (
    <Section title="Textos">
      <div className="space-y-2.5">
        {texts.map((t) => {
          const optional = t.kind === "caption" || t.kind === "scene"; // vacío: no se imprime
          return (
            <div key={`${t.key}-${t.page}`}>
              <div className="mb-1 flex justify-between text-xs text-stone-500">
                <span>
                  {TEXT_LABEL[t.kind]}
                  {optional && ` · pág. ${t.page}`}
                </span>
                {t.value !== t.auto && (
                  <button
                    type="button"
                    className="hover:text-accent hover:underline"
                    onClick={() => void edit({ op: "text", key: t.key, value: null })}
                  >
                    Automático
                  </button>
                )}
              </div>
              <InlineText
                block
                label={TEXT_LABEL[t.kind]}
                value={t.value}
                auto={t.auto}
                allowEmpty={optional}
                placeholder={optional ? "Sin texto" : t.auto}
                onSave={(v) => void edit({ op: "text", key: t.key, value: v })}
              />
            </div>
          );
        })}
      </div>
    </Section>
  );
}
