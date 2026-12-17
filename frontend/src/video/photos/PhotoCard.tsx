import { fmtDate } from "@/shared/lib/format";
import { Spinner } from "@/shared/ui/Spinner";
import type { Item, Override } from "../types";

export type OverrideFn = (id: string, state: Override) => void;

export function PhotoCard({
  item,
  busy,
  onOverride,
  showReason,
  highlight,
  dim,
}: {
  item: Item;
  busy: boolean;
  onOverride: OverrideFn;
  showReason?: boolean;
  highlight?: boolean;
  dim?: boolean;
}) {
  const pinned = item.override === "pinned";
  const excluded = item.override === "excluded";
  const reason = item.reasons.find((r) => r.code !== "duplicate");
  return (
    <figure
      className={`group relative overflow-hidden rounded-xl bg-white ring-1 dark:bg-stone-900 ${
        highlight ? "ring-2 ring-accent" : "ring-stone-200 dark:ring-stone-800"
      } ${dim && !highlight ? "opacity-60" : ""}`}
    >
      <a
        href={item.image}
        target="_blank"
        rel="noreferrer"
        className="block aspect-square bg-stone-200 dark:bg-stone-800"
      >
        <img src={item.thumb} alt={item.id} loading="lazy" className="size-full object-cover" />
      </a>
      <div className="pointer-events-none absolute inset-x-1.5 top-1.5 flex flex-wrap gap-1">
        {item.position !== null && (
          <span className="rounded-md bg-emerald-600 px-1.5 py-0.5 text-[11px] font-semibold text-white">
            #{item.position + 1}
          </span>
        )}
        {item.role === "opener" && <Badge className="bg-amber-600">Apertura</Badge>}
        {item.role === "closer" && <Badge className="bg-amber-600">Cierre</Badge>}
        {item.kind === "live" && <Badge className="bg-live">LIVE</Badge>}
        {pinned && <Badge className="bg-pin">Fijada</Badge>}
        {excluded && <Badge className="bg-red-700">Excluida</Badge>}
      </div>
      <div className="absolute top-1.5 right-1.5 flex gap-1 opacity-0 transition group-focus-within:opacity-100 group-hover:opacity-100 touch:opacity-100">
        {busy ? (
          <span className="rounded-md bg-black/70 p-1.5 text-white">
            <Spinner />
          </span>
        ) : (
          <>
            <IconButton
              label={pinned ? "Quitar fijada" : "Fijar (entra siempre)"}
              active={pinned}
              onClick={() => onOverride(item.id, pinned ? null : "pinned")}
            >
              📌
            </IconButton>
            <IconButton
              label={excluded ? "Quitar exclusión" : "Excluir (no entra nunca)"}
              active={excluded}
              onClick={() => onOverride(item.id, excluded ? null : "excluded")}
            >
              ⊘
            </IconButton>
          </>
        )}
      </div>
      <figcaption className="px-2 py-1.5 text-[11px] leading-tight">
        <div className="flex justify-between gap-1">
          <span className="truncate text-stone-600 dark:text-stone-300">
            {item.undated ? "Sin fecha fiable" : fmtDate(item.taken_at)}
          </span>
          <span className="font-semibold tabular-nums" title={scoreTitle(item)}>
            {item.score.total.toFixed(2)}
          </span>
        </div>
        {showReason && reason && (
          <div className="mt-0.5 truncate text-warn" title={reason.detail}>
            {reason.detail || reason.label}
          </div>
        )}
      </figcaption>
    </figure>
  );
}

function scoreTitle(it: Item): string {
  const s = it.score;
  return [
    `Estética ${s.aesthetic.toFixed(2)}`,
    `Técnica ${s.technical.toFixed(2)}`,
    `Personas ${s.people.toFixed(2)}`,
    `Movimiento ${s.motion.toFixed(2)}`,
  ].join(" · ");
}

function Badge({ children, className }: { children: string; className: string }) {
  return (
    <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-medium text-white ${className}`}>
      {children}
    </span>
  );
}

function IconButton({
  label,
  active,
  onClick,
  children,
}: {
  label: string;
  active: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={active}
      onClick={onClick}
      className={`grid size-7 place-items-center rounded-md text-sm text-white shadow ${
        active ? "bg-accent" : "bg-black/65 hover:bg-black/85"
      }`}
    >
      {children}
    </button>
  );
}
