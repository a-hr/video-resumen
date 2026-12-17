import { describe, expect, it } from "vitest";
import type { Crop, Quad } from "../types";
import { frameQuad, quadBounds, toPhoto } from "./framing";
import rawCases from "../../../../tests/fixtures/framing_cases.json";

type Case = {
  size: [number, number];
  slot_aspect: number;
  crop: Omit<Crop, "x" | "y"> & { cx: number; cy: number };
  quad: Quad;
};

// Calculados con `frame_quad` de framing.py
const cases = rawCases as unknown as Case[];

describe("da lo mismo que framing.py", () => {
  it.each(cases.map((c, i) => [i + 1, c] as const))("caso %i", (_, { size, slot_aspect, crop, quad }) => {
    const { cx, cy, ...turns } = crop;
    const got = frameQuad(slot_aspect, ...size, { x: cx, y: cy, ...turns }).quad;
    const off = got.flatMap(([x, y], i) => [Math.abs(x - quad[i]![0]), Math.abs(y - quad[i]![1])]);
    expect(Math.max(...off)).toBeLessThan(1e-9);
  });
});

const turned: Crop = {
  x: 0.9,
  y: 0.1,
  zoom: 1.2,
  angle: 20,
  yaw: 10,
  pitch: -15,
  flip_x: false,
  flip_y: false,
};

it("nunca se sale de la foto", () => {
  const [x, y, w, h] = quadBounds(frameQuad(1.5, 4000, 3000, turned).quad);
  expect(Math.min(x, y)).toBeGreaterThanOrEqual(0);
  expect(Math.max(x + w, y + h)).toBeLessThanOrEqual(1);
});

it("toPhoto lleva las esquinas del hueco a las del cuadrilátero", () => {
  const { quad } = frameQuad(1.5, 4000, 3000, turned);
  const unit = [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ] as const;
  unit.forEach(([u, v], i) => {
    const [x, y] = toPhoto(quad, u, v);
    expect(x).toBeCloseTo(quad[i]![0], 9);
    expect(y).toBeCloseTo(quad[i]![1], 9);
  });
});
