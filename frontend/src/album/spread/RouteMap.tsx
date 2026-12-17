import type { AlbumDoc, MapEl } from "../types";
import { box, fontFamily, PT_MM } from "./geometry";

/** Mapa de la ruta: el plano o la costa detrás, y encima las paradas con su nombre. */
export function RouteMap({ el, dx, album }: { el: MapEl; dx: number; album: AlbumDoc }) {
  const [x, y, w, h] = el.rect;
  const ground = el.base ? el.base.ground : el.land.length ? el.land_fill : album.style.paper;
  return (
    <svg style={{ ...box(el.rect, dx), overflow: "visible" }} viewBox={`0 0 ${w} ${h}`} aria-hidden>
      {el.base && (
        <image
          href={el.base.svg}
          x={el.base.rect[0] - x}
          y={el.base.rect[1] - y}
          width={el.base.rect[2]}
          height={el.base.rect[3]}
        />
      )}
      {el.land.length > 0 && (
        <path
          d={el.land.map((r) => `M${r.map((p) => p.join(" ")).join("L")}Z`).join("")}
          fill={el.land_fill}
          fillRule="evenodd"
          stroke={el.land_stroke}
          strokeWidth={el.land_stroke_mm}
          strokeLinejoin="round"
        />
      )}
      {el.polylines.map((line, i) => (
        <polyline
          key={i}
          points={line.map((p) => p.join(",")).join(" ")}
          fill="none"
          stroke={el.stroke}
          strokeWidth={el.stroke_mm}
          strokeDasharray={el.dash_mm?.join(" ")}
          strokeLinejoin="round"
        />
      ))}
      {el.points.map((p, i) => (
        <circle
          key={i}
          cx={p.x}
          cy={p.y}
          r={p.r}
          fill={el.fill}
          stroke={ground}
          strokeWidth={Math.min(0.3, p.r * 0.5)}
          paintOrder="stroke"
        />
      ))}
      {el.labels.map((l, i) => (
        <text
          key={i}
          x={l.x}
          y={l.y}
          textAnchor={l.anchor}
          fontSize={l.size_pt * PT_MM}
          fontFamily={fontFamily(l.font)}
          fontWeight={l.weight ?? undefined}
          fill={l.color ?? album.style.ink}
          stroke={el.halo_mm ? ground : undefined}
          strokeWidth={el.halo_mm ? 2 * el.halo_mm : undefined}
          strokeLinejoin="round"
          paintOrder="stroke"
        >
          {l.text}
        </text>
      ))}
    </svg>
  );
}
