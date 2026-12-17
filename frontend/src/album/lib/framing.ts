import { clamp } from "@/shared/lib/math";
import type { Crop, Quad, Rect } from "../types";

/**
 * Encuadres con giro. La misma cuenta que `src/resumen/album/geometry/framing.py` (allí está explicada):
 * si cambia una, cambia la otra. `framing.test.ts` comprueba que dan lo mismo.
 */
const FOCAL = 0.8;
export const MAX_TILT = 30;
const CORNERS: Quad = [
  [-0.5, -0.5],
  [0.5, -0.5],
  [0.5, 0.5],
  [-0.5, 0.5],
];
type Point = Quad[number];

/** Lo mismo a cada esquina. */
const corners = <T>([a, b, c, d]: Quad, f: (p: Point) => T): [T, T, T, T] => [f(a), f(b), f(c), f(d)];
const rad = (deg: number) => (deg * Math.PI) / 180;

export const PLAIN = { angle: 0, yaw: 0, pitch: 0, flip_x: false, flip_y: false };
export const isTurned = (c: Crop) => !!(c.angle || c.yaw || c.pitch || c.flip_x || c.flip_y);

function offsets(s: number, aspect: number, f: number, c: Crop): Quad {
  const [ca, sa] = [Math.cos(rad(-c.angle)), Math.sin(rad(-c.angle))];
  const [cy, sy] = [Math.cos(rad(c.yaw)), Math.sin(rad(c.yaw))];
  const [cp, sp] = [Math.cos(rad(c.pitch)), Math.sin(rad(c.pitch))];
  return corners(CORNERS, ([u, v]) => {
    const x0 = u * aspect * s * (c.flip_x ? -1 : 1);
    const y0 = v * s * (c.flip_y ? -1 : 1);
    const z0 = x0 * sy;
    const z = y0 * sp + z0 * cp;
    const k = f / (f + z);
    const x = x0 * cy * k;
    const y = (y0 * cp - z0 * sp) * k;
    return [x * ca - y * sa, x * sa + y * ca];
  });
}

/** Esquinas del hueco sobre la foto (0–1) y el centro que de verdad tiene, sin salirse de ella. */
export function frameQuad(
  aspect: number,
  w: number,
  h: number,
  c: Crop,
): { quad: Quad; x: number; y: number } {
  const diag = Math.hypot(w, h);
  const f = FOCAL * diag;
  const span = (p: Quad, i: 0 | 1): Point => {
    const v = p.map((q) => q[i]);
    return [Math.min(...v), Math.max(...v)];
  };
  let [lo, hi] = [0, (1.4 * diag) / Math.hypot(aspect, 1)];
  for (let i = 0; i < 50; i++) {
    const mid = (lo + hi) / 2;
    const p = offsets(mid, aspect, f, c);
    const [[x0, x1], [y0, y1]] = [span(p, 0), span(p, 1)];
    if (x1 - x0 <= w && y1 - y0 <= h) lo = mid;
    else hi = mid;
  }
  const p = offsets(lo / Math.max(1, c.zoom), aspect, f, c);
  const [[x0, x1], [y0, y1]] = [span(p, 0), span(p, 1)];
  const x = Math.min(Math.max(c.x * w, -x0), w - x1);
  const y = Math.min(Math.max(c.y * h, -y0), h - y1);
  return {
    quad: corners(p, ([a, b]): Point => [clamp((x + a) / w, 0, 1), clamp((y + b) / h, 0, 1)]),
    x: x / w,
    y: y / h,
  };
}

type Matrix = [number, number, number, number, number, number, number, number, number]; // por filas

/** Del hueco (0–1) a la foto (0–1). */
function homography(quad: Quad): Matrix {
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = quad;
  const [dx1, dx2, sx] = [x1 - x2, x3 - x2, x0 - x1 + x2 - x3];
  const [dy1, dy2, sy] = [y1 - y2, y3 - y2, y0 - y1 + y2 - y3];
  const det = dx1 * dy2 - dx2 * dy1;
  const g = (sx * dy2 - dx2 * sy) / det;
  const i = (dx1 * sy - sx * dy1) / det;
  return [x1 - x0 + g * x1, x3 - x0 + i * x3, x0, y1 - y0 + g * y1, y3 - y0 + i * y3, y0, g, i, 1];
}

/** Punto de la foto que cae en (u, v) del hueco. */
export function toPhoto(quad: Quad, u: number, v: number): Point {
  const m = homography(quad);
  const k = m[6] * u + m[7] * v + m[8];
  return [(m[0] * u + m[1] * v + m[2]) / k, (m[3] * u + m[4] * v + m[5]) / k];
}

/**
 * `transform` CSS de la foto (de `iw` × `ih` px en pantalla) para que el cuadrilátero llene un marco
 * de `fw` × `fh`.
 */
export function cssWarp(quad: Quad, fw: number, fh: number, iw: number, ih: number): string {
  const [a, b, c, d, e, f, g, h, i] = homography(quad);
  // Inversa, de la foto al hueco: los adjuntos entre el último (en una homografía el factor da igual)
  const s = a * e - b * d;
  const [A, B, C] = [(e * i - f * h) / s, (c * h - b * i) / s, (b * f - c * e) / s];
  const [D, E, F] = [(f * g - d * i) / s, (a * i - c * g) / s, (c * d - a * f) / s];
  const [G, H] = [(d * h - e * g) / s, (b * g - a * h) / s];
  const m = [
    ...[(A * fw) / iw, (D * fh) / iw, 0, G / iw],
    ...[(B * fw) / ih, (E * fh) / ih, 0, H / ih],
    ...[0, 0, 1, 0],
    ...[C * fw, F * fh, 0, 1],
  ];
  return `matrix3d(${m.map((v) => v.toPrecision(10)).join(",")})`;
}

/** Caja que envuelve el cuadrilátero. */
export function quadBounds(quad: Quad): Rect {
  const xs = quad.map((p) => p[0]);
  const ys = quad.map((p) => p[1]);
  return [
    Math.min(...xs),
    Math.min(...ys),
    Math.max(...xs) - Math.min(...xs),
    Math.max(...ys) - Math.min(...ys),
  ];
}

/** Ancho y alto (px de la foto) del lado más corto de cada par: la resolución que hay. */
export function quadPx(quad: Quad, w: number, h: number): [number, number] {
  const [a, b, c, d] = corners(quad, ([x, y]): Point => [x * w, y * h]);
  const dist = (p: Point, q: Point) => Math.hypot(p[0] - q[0], p[1] - q[1]);
  return [Math.min(dist(a, b), dist(d, c)), Math.min(dist(a, d), dist(b, c))];
}
