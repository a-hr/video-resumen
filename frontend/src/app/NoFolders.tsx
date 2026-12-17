import type { ReactNode } from "react";
import { useState } from "react";
import { Button } from "@/shared/ui/Button";
import { EmptyCard } from "@/shared/ui/EmptyCard";
import { Spinner } from "@/shared/ui/Spinner";
import type { FoldersStatus } from "./useFolders";

const Code = ({ children }: { children: ReactNode }) => (
  <code className="rounded bg-stone-100 px-1 py-0.5 text-stone-800 dark:bg-stone-800 dark:text-stone-200">
    {children}
  </code>
);

const STEPS: { title: string; text: ReactNode }[] = [
  {
    title: "Crea una carpeta para el viaje",
    text: (
      <>
        Dentro de <Code>samples/</Code>, en la carpeta de este proyecto. Si <Code>samples/</Code> no existe,
        créala también. Por ejemplo: <Code>samples/Oporto/</Code>
      </>
    ),
  },
  {
    title: "Copia dentro las fotos",
    text: "En HEIC o JPG. Si son Live Photos, copia también sus ficheros MOV: así el vídeo puede usarlas en movimiento.",
  },
  {
    title: "Pulsa «Volver a buscar»",
    text: "La carpeta aparecerá aquí, lista para hacer el vídeo o el álbum.",
  },
];

/** Lo que se ve mientras no hay carpetas: cargando, esperando a la API, un error o los primeros pasos. */
export function NoFolders({
  status,
  error,
  onRetry,
}: {
  status: FoldersStatus;
  error: string | null;
  onRetry: () => Promise<void>;
}) {
  if (status === "loading") {
    return (
      <p role="status" className="mt-10 flex items-center justify-center gap-2 text-stone-500">
        <Spinner /> Buscando tus carpetas…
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
          title="No se han podido leer las carpetas"
          action={<Button onClick={() => void onRetry()}>Reintentar</Button>}
        >
          {error}
        </EmptyCard>
      </div>
    );
  }
  return <FirstSteps onSearch={onRetry} />;
}

function FirstSteps({ onSearch }: { onSearch: () => Promise<void> }) {
  const [searching, setSearching] = useState(false);
  const [searched, setSearched] = useState(false);
  async function search() {
    setSearching(true);
    await onSearch();
    setSearching(false);
    setSearched(true);
  }
  return (
    <EmptyCard
      title="Aún no hay ninguna carpeta de fotos"
      action={
        <>
          <Button onClick={() => void search()} disabled={searching}>
            {searching && <Spinner />} Volver a buscar
          </Button>
          <p role="status" className="mt-2 min-h-5 text-sm text-stone-500">
            {searched && !searching && "Sigue sin haber ninguna carpeta en samples/."}
          </p>
          <p className="mt-2 text-xs text-stone-500">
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
