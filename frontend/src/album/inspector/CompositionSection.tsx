import { Button } from "@/shared/ui/Button";
import { Section } from "../components/Section";
import { photosOf } from "../lib/model";
import type { Spread } from "../types";
import type { EditFn } from "../useAlbum";

/** Maquetas de las páginas con una sola foto (portada, aperturas y cierre). */
const SINGLE: Partial<Record<Spread["kind"], { id: string; label: string }[]>> = {
  front: [
    { id: "front-photo-bleed", label: "A sangre" },
    { id: "front-photo-mat", label: "Con margen" },
  ],
  opening: [
    { id: "opening-photo-bleed", label: "A sangre" },
    { id: "opening-photo-bleed-outer", label: "Hasta el borde" },
    { id: "opening-photo-mat", label: "Con margen" },
  ],
  closing: [
    { id: "closing-top", label: "Arriba" },
    { id: "closing-side", label: "Al lado" },
  ],
};

export function CompositionSection({ spread, busy, edit }: { spread: Spread; busy: boolean; edit: EditFn }) {
  const [photo, ...others] = photosOf(spread);
  const templates = SINGLE[spread.kind];
  if (!photo || others.length || !templates) return null;
  return (
    <Section title="Composición">
      <div className="flex flex-wrap gap-2">
        {templates.map((t) => (
          <Button
            key={t.id}
            variant={spread.templates.includes(t.id) ? "primary" : "secondary"}
            disabled={busy}
            onClick={() => void edit({ op: "template", id: photo.photo_id, template: t.id })}
          >
            {t.label}
          </Button>
        ))}
      </div>
    </Section>
  );
}
