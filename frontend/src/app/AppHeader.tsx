import { Segmented } from "@/shared/ui/Segmented";
import type { Mode } from "./mode";

const TEXTS: Record<Mode, { title: string; motto: string }> = {
  video: { title: "🎞️ Vídeo resumen", motto: "Tus fotos, al ritmo de tu canción" },
  album: { title: "📖 Álbum", motto: "Tu viaje, en un libro de 30 × 30 cm" },
};

export function AppHeader({ mode, onMode }: { mode: Mode; onMode: (m: Mode) => void }) {
  const { title, motto } = TEXTS[mode];
  return (
    <header className="border-b border-stone-200 bg-white/70 backdrop-blur dark:border-stone-800 dark:bg-stone-950/70">
      <div className="mx-auto flex max-w-[1680px] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 lg:px-6">
        <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
        <div className="w-44">
          <Segmented<Mode>
            label="Qué quieres hacer"
            value={mode}
            onChange={onMode}
            options={[
              { value: "video", label: "Vídeo" },
              { value: "album", label: "Álbum" },
            ]}
          />
        </div>
        <span className="text-sm text-stone-500">{motto} · todo se procesa en este ordenador</span>
      </div>
    </header>
  );
}
