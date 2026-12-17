import { useMemo, useState } from "react";
import type { Item, Selection } from "../types";
import type { OverrideFn } from "./PhotoCard";
import { PhotoCard } from "./PhotoCard";

type Tab = "selected" | "candidate" | "discarded" | "duplicates";

/** Las fotos según en qué han quedado, con las descartadas agrupadas por motivo. */
function sortOut({ items, selected }: Selection) {
  const byId = new Map(items.map((it) => [it.id, it]));
  const byReason = new Map<string, Item[]>();
  for (const it of items) {
    const reason = it.status === "discarded" && it.reasons.find((r) => r.code !== "duplicate");
    if (reason) byReason.set(reason.label, [...(byReason.get(reason.label) ?? []), it]);
  }
  return {
    byId,
    byReason,
    selected: selected.flatMap((id) => byId.get(id) ?? []),
    candidates: items.filter((it) => it.status === "candidate").sort((a, b) => b.score.total - a.score.total),
    discarded: [...byReason.values()].reduce((n, group) => n + group.length, 0),
  };
}

export function PhotoGrid({
  selection,
  busyId,
  onOverride,
}: {
  selection: Selection;
  busyId: string | null;
  onOverride: OverrideFn;
}) {
  const [tab, setTab] = useState<Tab>("selected");
  const { byId, byReason, selected, candidates, discarded } = useMemo(() => sortOut(selection), [selection]);

  const tabs: { id: Tab; label: string; count: number }[] = [
    { id: "selected", label: "Seleccionadas", count: selected.length },
    { id: "candidate", label: "Candidatas", count: candidates.length },
    { id: "discarded", label: "Descartadas", count: discarded },
    { id: "duplicates", label: "Duplicados", count: selection.dup_groups.length },
  ];

  return (
    <section aria-label="Fotos">
      <div
        role="group"
        aria-label="Qué fotos ver"
        className="mb-4 flex flex-wrap gap-1 border-b border-stone-200 dark:border-stone-800"
      >
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            aria-pressed={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm transition ${
              tab === t.id
                ? "border-accent font-medium text-stone-900 dark:text-white"
                : "border-transparent text-stone-500 hover:text-stone-800 dark:hover:text-stone-200"
            }`}
          >
            {t.label} <span className="tabular-nums text-stone-400">{t.count}</span>
          </button>
        ))}
      </div>

      {tab === "selected" && (
        <>
          <p className="mb-3 text-sm text-stone-500 dark:text-stone-400">
            En el orden del vídeo. {selection.moments.length} momentos:{" "}
            {selection.moments.map((m) => m.label).join(" · ")}
          </p>
          <Grid items={selected} busyId={busyId} onOverride={onOverride} />
        </>
      )}
      {tab === "candidate" && (
        <>
          <p className="mb-3 text-sm text-stone-500 dark:text-stone-400">
            Válidas pero sin hueco en el vídeo. Fija una para que entre.
          </p>
          <Grid items={candidates} busyId={busyId} onOverride={onOverride} small />
        </>
      )}
      {tab === "discarded" &&
        (discarded === 0 ? (
          <p className="text-sm text-stone-500">Ningún descarte por calidad.</p>
        ) : (
          [...byReason.entries()].map(([label, items]) => (
            <div key={label} className="mb-6">
              <h3 className="mb-2 text-sm font-semibold">
                {label} <span className="font-normal text-stone-400">{items.length}</span>
              </h3>
              <Grid items={items} busyId={busyId} onOverride={onOverride} small showReason />
            </div>
          ))
        ))}
      {tab === "duplicates" && (
        <div className="space-y-4">
          <p className="text-sm text-stone-500 dark:text-stone-400">
            Fotos casi iguales: de cada grupo entra solo la mejor (borde azul).
          </p>
          {selection.dup_groups.map((g) => (
            <div
              key={g.id}
              className="rounded-xl bg-white p-3 ring-1 ring-stone-200 dark:bg-stone-900 dark:ring-stone-800"
            >
              <h3 className="mb-2 text-xs text-stone-500">
                Grupo {g.id} · {g.members.length} fotos
              </h3>
              <div className="scroll-thin flex gap-2 overflow-x-auto pb-1">
                {g.members
                  .flatMap((id) => byId.get(id) ?? [])
                  .map((it) => (
                    <div key={it.id} className="w-32 flex-none">
                      <PhotoCard
                        item={it}
                        busy={busyId === it.id}
                        onOverride={onOverride}
                        highlight={it.id === g.kept}
                        dim={it.id !== g.kept}
                      />
                    </div>
                  ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function Grid({
  items,
  busyId,
  onOverride,
  small,
  showReason,
}: {
  items: Item[];
  busyId: string | null;
  onOverride: OverrideFn;
  small?: boolean;
  showReason?: boolean;
}) {
  return (
    <div
      className={`grid gap-3 ${
        small
          ? "grid-cols-[repeat(auto-fill,minmax(120px,1fr))]"
          : "grid-cols-[repeat(auto-fill,minmax(150px,1fr))]"
      }`}
    >
      {items.map((it) => (
        <PhotoCard
          key={it.id}
          item={it}
          busy={busyId === it.id}
          onOverride={onOverride}
          showReason={showReason}
        />
      ))}
    </div>
  );
}
