import { describe, expect, it } from "vitest";
import { frameQuad, quadBounds } from "../lib/framing";
import type { Rect } from "../types";
import { degrees, fromWindow, norm } from "./cropMath";

describe("norm", () => {
  it.each([
    [0, 0],
    [90, 90],
    [180, -180],
    [270, -90],
    [-270, 90],
    [725, 5],
  ])("%s° → %s°", (deg, out) => expect(norm(deg)).toBeCloseTo(out));
});

it("degrees redondea a décimas, con coma y sin −0", () => {
  expect(degrees(12.34)).toBe("12,3°");
  expect(degrees(-0.04)).toBe("0°");
});

describe("fromWindow", () => {
  it.each<[string, Rect, number, number, number]>([
    ["foto vertical en hueco cuadrado", [0, 0.2, 1, 0.75], 1, 3000, 4000],
    ["con zoom, hacia una esquina", [0.1, 0.5, 0.5, 0.375], 1, 3000, 4000],
    ["apaisada en hueco vertical", [0.3, 0, 0.421875, 1], 0.75, 4000, 2250],
  ])("el editor empieza justo donde estaba el encuadre: %s", (_, window, slot, w, h) => {
    const { quad } = frameQuad(slot, w, h, fromWindow({ crop: window }, slot, w / h));
    quadBounds(quad).forEach((v, i) => expect(v).toBeCloseTo(window[i]!, 9));
  });
});
