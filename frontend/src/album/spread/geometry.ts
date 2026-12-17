import type { CSSProperties } from "react";
import type { Rect } from "../types";

export const PT_MM = 25.4 / 72;

/** Milímetros del libro en pantalla: `--mm` son los px que mide cada uno. */
export const mm = (v: number) => `calc(${v.toFixed(3)} * var(--mm))`;

export const box = ([x, y, w, h]: Rect, dx = 0): CSSProperties => ({
  position: "absolute",
  left: mm(x - dx),
  top: mm(y),
  width: mm(w),
  height: mm(h),
});

export const fontFamily = (key: string) =>
  `"album-${key}", ${key.startsWith("serif") ? '"Iowan Old Style", Georgia, serif' : '"Helvetica Neue", sans-serif'}`;
