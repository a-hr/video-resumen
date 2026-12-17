import { useId, useMemo, useRef, useState } from "react";
import type { TimelineData } from "../types";

const PX = 64; // píxeles por segundo
const LANES = {
  shots: [6, 88],
  text: [100, 16],
  wave: [126, 80],
  energy: [222, 56],
  axis: [288, 16],
} as const;
const H = 310;

/** Vista de depuración: forma de onda con beats, energía y los planos encima. */
export function TimelineView({ data }: { data: TimelineData }) {
  const { timeline: T, song: S, thumbs } = data;
  const W = Math.ceil(T.duration * PX) + 30;
  const X0 = 14;
  const sx = (t: number) => X0 + t * PX;
  const [hover, setHover] = useState<{ t: number; x: number; y: number } | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const clipId = useId();
  const downs = useMemo(() => new Set(T.downbeats.map((b) => b.toFixed(3))), [T]);

  const wavePath = useMemo(() => {
    const [wy, wh] = LANES.wave;
    const mid = wy + wh / 2;
    let d = "";
    const i0 = Math.floor(T.audio.start * S.wave_hz);
    const i1 = Math.min(S.wave.length, Math.ceil((T.audio.start + T.duration) * S.wave_hz));
    for (let i = i0; i < i1; i++) {
      const t = i / S.wave_hz - T.audio.start;
      const [mn, mx] = S.wave[i] ?? [0, 0];
      d += `M${sx(t).toFixed(1)} ${(mid - (mx * wh) / 2).toFixed(1)}V${(mid - (mn * wh) / 2).toFixed(1)}`;
    }
    return d;
  }, [T, S]);

  const energyPath = useMemo(() => {
    const [ey, eh] = LANES.energy;
    return T.energy
      .map((e, i) => `${i ? "L" : "M"}${sx(i / T.energy_hz).toFixed(1)} ${(ey + eh - e * eh).toFixed(1)}`)
      .join("");
  }, [T]);

  const fps = T.format.fps;
  const cutsOk = T.shots.every((s) => T.beats.some((b) => Math.round(b * fps) === s.start_frame));
  const hovered = hover
    ? (T.shots.find((s) => hover.t >= s.start && hover.t < s.end) ?? T.shots.at(-1))
    : null;

  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-stone-500 dark:text-stone-400">
        <span>
          {T.shots.length} planos · {T.duration.toFixed(2)} s · {Math.round(T.audio.tempo)} BPM · desde{" "}
          {T.audio.start.toFixed(2)} s
        </span>
        <span className={cutsOk ? "text-emerald-700 dark:text-emerald-400" : "text-red-600"}>
          {cutsOk ? "✓ Todos los cortes caen en un beat" : "✗ Hay cortes fuera de beat"}
        </span>
        <Legend color="var(--color-accent)" label="Foto (Ken Burns)" />
        <Legend color="var(--color-live)" label="Live en movimiento" />
        <Legend color="currentColor" label="Corte" line />
      </div>
      <SongOverview data={data} />
      <div className="scroll-thin relative mt-2 overflow-x-auto rounded-xl bg-white ring-1 ring-stone-200 dark:bg-stone-900 dark:ring-stone-800">
        <svg
          ref={svgRef}
          width={W}
          height={H}
          role="img"
          aria-label={`Montaje de ${T.shots.length} planos sobre los beats de la canción`}
          className="text-stone-900 dark:text-stone-100"
          onPointerMove={(e) => {
            const r = svgRef.current!.getBoundingClientRect();
            setHover({
              t: Math.min(T.duration, Math.max(0, (e.clientX - r.left - X0) / PX)),
              x: e.clientX,
              y: e.clientY,
            });
          }}
          onPointerLeave={() => setHover(null)}
        >
          {T.beats.map((b) => {
            const isDown = downs.has(b.toFixed(3));
            return (
              <line
                key={b}
                x1={sx(b)}
                x2={sx(b)}
                y1={LANES.wave[0]}
                y2={LANES.energy[0] + LANES.energy[1]}
                className={
                  isDown ? "stroke-stone-400 dark:stroke-stone-500" : "stroke-stone-200 dark:stroke-stone-800"
                }
                strokeWidth={isDown ? 1.5 : 1}
              />
            );
          })}
          <path d={wavePath} className="stroke-stone-300 dark:stroke-stone-600" strokeWidth={2} fill="none" />
          <path
            d={energyPath}
            className="stroke-stone-600 dark:stroke-stone-300"
            strokeWidth={2}
            fill="none"
            strokeLinejoin="round"
          />
          <text x={X0} y={LANES.wave[0] - 3} className="fill-stone-400 text-[10px]">
            Forma de onda
          </text>
          <text x={X0} y={LANES.energy[0] - 3} className="fill-stone-400 text-[10px]">
            Energía
          </text>

          {T.texts.map((t) => (
            <g key={t.kind}>
              <rect
                x={sx(t.start)}
                y={LANES.text[0]}
                width={Math.max(2, (t.end - t.start) * PX)}
                height={LANES.text[1]}
                rx={4}
                fill="#6250d6"
                opacity={0.3}
              />
              <text x={sx(t.start) + 5} y={LANES.text[0] + 12} className="fill-current text-[10px]">
                {t.kind === "title" ? "Título: " : "Cierre: "}
                {t.text}
              </text>
            </g>
          ))}

          {T.shots.map((s) => {
            const x = sx(s.start);
            const w = Math.max(4, (s.end - s.start) * PX - 2);
            const [y, h] = LANES.shots;
            const live = s.media.type === "video";
            return (
              <g key={s.index}>
                <clipPath id={`${clipId}-${s.index}`}>
                  <rect x={x} y={y} width={w} height={h - 14} rx={4} />
                </clipPath>
                <image
                  href={thumbs[s.photo_id]}
                  x={x}
                  y={y}
                  width={w}
                  height={h - 14}
                  preserveAspectRatio="xMidYMid slice"
                  clipPath={`url(#${clipId}-${s.index})`}
                />
                <rect
                  x={x}
                  y={y + h - 12}
                  width={w}
                  height={4}
                  rx={2}
                  fill={live ? "var(--color-live)" : "var(--color-accent)"}
                />
                <text x={x + 2} y={y + h} className="fill-stone-500 text-[10px]">
                  #{s.index + 1}
                  {live ? " ▶" : ""}
                  {s.transition_in.type === "crossfade" ? " ⨯" : ""}
                </text>
                <line
                  x1={x}
                  x2={x}
                  y1={y}
                  y2={LANES.axis[0]}
                  className="stroke-current"
                  strokeWidth={1.5}
                  opacity={0.75}
                />
              </g>
            );
          })}
          <line
            x1={sx(T.duration)}
            x2={sx(T.duration)}
            y1={LANES.shots[0]}
            y2={LANES.axis[0]}
            className="stroke-current"
            strokeWidth={1.5}
          />

          {Array.from({ length: Math.floor(T.duration / 5) + 1 }, (_, i) => i * 5).map((t) => (
            <text
              key={t}
              x={sx(t)}
              y={LANES.axis[0] + 12}
              textAnchor="middle"
              className="fill-stone-400 text-[10px]"
            >
              {t} s
            </text>
          ))}
          {hover && (
            <line x1={sx(hover.t)} x2={sx(hover.t)} y1={0} y2={H} className="stroke-current" opacity={0.45} />
          )}
        </svg>
      </div>
      {hover && hovered && (
        <div
          className="pointer-events-none fixed z-50 min-w-48 rounded-lg bg-white p-2.5 text-xs shadow-lg ring-1 ring-stone-200 dark:bg-stone-800 dark:ring-stone-700"
          style={{ left: Math.min(hover.x + 14, window.innerWidth - 220), top: hover.y + 14 }}
        >
          <div className="mb-1 text-sm font-semibold tabular-nums">
            {hover.t.toFixed(2)} s · fotograma {Math.round(hover.t * fps)}
          </div>
          <Row k="Plano" v={`#${hovered.index + 1} · ${hovered.photo_id}`} />
          <Row k="Duración" v={`${(hovered.end - hovered.start).toFixed(2)} s · ${hovered.beats} beats`} />
          <Row
            k="Tipo"
            v={hovered.media.type === "video" ? `Live ▶ ×${hovered.media.speed}` : "Foto · Ken Burns"}
          />
          <Row k="Encuadre" v={hovered.fit === "cover" ? "recorte" : "fondo desenfocado"} />
          <Row k="Energía" v={hovered.energy.toFixed(2)} />
        </div>
      )}
    </div>
  );
}

function SongOverview({ data }: { data: TimelineData }) {
  const { timeline: T, song: S } = data;
  const W = 1000;
  const Hh = 56;
  const sx = (t: number) => (t / S.duration) * W;
  const d = S.energy
    .map((e, i) => `${i ? "L" : "M"}${sx(i / S.energy_hz).toFixed(1)} ${(Hh - 4 - e * (Hh - 10)).toFixed(1)}`)
    .join("");
  return (
    <svg
      viewBox={`0 0 ${W} ${Hh}`}
      className="h-14 w-full rounded-xl bg-white ring-1 ring-stone-200 dark:bg-stone-900 dark:ring-stone-800"
      preserveAspectRatio="none"
      role="img"
      aria-label="Canción completa con el tramo usado"
    >
      <rect
        x={sx(T.audio.start)}
        y={2}
        width={sx(T.duration)}
        height={Hh - 4}
        fill="var(--color-accent)"
        opacity={0.15}
        rx={3}
      />
      <path
        d={d}
        fill="none"
        className="stroke-stone-500"
        strokeWidth={1.2}
        vectorEffect="non-scaling-stroke"
      />
      <line
        x1={sx(S.intro_end)}
        x2={sx(S.intro_end)}
        y1={2}
        y2={Hh - 2}
        stroke="#6250d6"
        strokeDasharray="4 3"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

function Legend({ color, label, line }: { color: string; label: string; line?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <i className="inline-block rounded-sm" style={{ background: color, width: 12, height: line ? 2 : 8 }} />
      {label}
    </span>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3 text-stone-500 dark:text-stone-400">
      <span>{k}</span>
      <span className="font-medium text-stone-900 tabular-nums dark:text-stone-100">{v}</span>
    </div>
  );
}
