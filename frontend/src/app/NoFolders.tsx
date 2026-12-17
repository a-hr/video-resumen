import { Button } from "@/shared/ui/Button";
import { EmptyCard } from "@/shared/ui/EmptyCard";
import { Spinner } from "@/shared/ui/Spinner";
import type { FoldersStatus } from "./useFolders";

const STEPS: { title: string; text: string }[] = [
  {
    title: "Reúne sus fotos en una carpeta",
    text: "En HEIC o JPG. Si son Live Photos, deja junto a ellas sus ficheros MOV: así el vídeo puede usarlas en movimiento.",
  },
  {
    title: "Pulsa «Añadir viaje»",
    text: "Elige esa carpeta, esté donde esté, y ponle nombre al viaje.",
  },
  {
    title: "Haz el vídeo o el álbum",
    text: "Las fotos se analizan una sola vez y sirven para los dos.",
  },
];

/** Lo que se ve mientras no hay viajes: cargando, esperando a la API, un error o los primeros pasos. */
export function NoFolders({
  status,
  error,
  onRetry,
  onAdd,
}: {
  status: FoldersStatus;
  error: string | null;
  onRetry: () => Promise<void>;
  onAdd: () => void;
}) {
  if (status === "loading") {
    return (
      <p role="status" className="mt-10 flex items-center justify-center gap-2 text-stone-500">
        <Spinner /> Buscando tus viajes…
      </p>
    );
  }
  if (status === "waiting") {
    return (
      <div role="status">
        <EmptyCard
          title="Esperando a que arranque la app…"
          action={
            <Button variant="secondary" onClick={() => void onRetry()}>
              Probar ahora
            </Button>
          }
        >
          La parte que trabaja con las fotos aún no responde. Se vuelve a intentar solo cada pocos segundos;
          si tarda, mira si hay algún error en la terminal donde la arrancaste.
        </EmptyCard>
      </div>
    );
  }
  if (status === "error") {
    return (
      <div role="alert">
        <EmptyCard
          title="No se han podido leer los viajes"
          action={<Button onClick={() => void onRetry()}>Reintentar</Button>}
        >
          {error}
        </EmptyCard>
      </div>
    );
  }
  return <FirstSteps onAdd={onAdd} />;
}

function FirstSteps({ onAdd }: { onAdd: () => void }) {
  return (
    <EmptyCard
      title="Empieza por añadir un viaje"
      action={
        <>
          <Button onClick={onAdd}>Añadir viaje</Button>
          <p className="mt-4 text-xs text-stone-500">
            La app solo lee tus fotos: nunca las modifica, las mueve ni las borra, y no salen de este
            ordenador.
          </p>
        </>
      }
    >
      <ol className="mx-auto mt-5 mb-6 max-w-md space-y-4 text-left">
        {STEPS.map((step, i) => (
          <li key={step.title} className="flex gap-3">
            <span
              aria-hidden
              className="grid size-6 flex-none place-items-center rounded-full bg-stone-200 text-xs font-semibold text-stone-700 dark:bg-stone-800 dark:text-stone-200"
            >
              {i + 1}
            </span>
            <div>
              <p className="font-medium text-stone-900 dark:text-stone-100">{step.title}</p>
              <p className="mt-0.5">{step.text}</p>
            </div>
          </li>
        ))}
      </ol>
    </EmptyCard>
  );
}
