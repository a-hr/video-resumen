import { describe, expect, it } from "vitest";
import { fmtDate, fmtTime } from "./format";

describe("fmtTime", () => {
  it.each([
    [0, "0:00"],
    [9.4, "0:09"],
    [59.6, "1:00"],
    [119.7, "2:00"],
    [125, "2:05"],
    [3600, "60:00"],
  ])("%s s → %s", (seconds, text) => expect(fmtTime(seconds)).toBe(text));
});

describe("fmtDate", () => {
  // Sea cual sea la zona horaria de este ordenador, la hora es la del reloj de la foto
  it.each([
    "2026-05-01T10:00:00+01:00",
    "2026-05-01T10:00:00-08:00",
    "2026-05-01T10:00:00Z",
    "2026-05-01T10:00:00",
  ])("%s son las 10:00", (iso) => {
    expect(fmtDate(iso)).toContain("10:00");
    expect(fmtDate(iso)).toMatch(/^1 may/);
  });
});
