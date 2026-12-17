import { beforeEach, describe, expect, it, vi } from "vitest";
import { readStored, readStoredJson, writeStored } from "./storage";

function memoryStorage(): Pick<Storage, "getItem" | "setItem" | "removeItem"> {
  const data = new Map<string, string>();
  return {
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => void data.set(k, v),
    removeItem: (k) => void data.delete(k),
  };
}

describe("con almacenamiento", () => {
  beforeEach(() => vi.stubGlobal("localStorage", memoryStorage()));

  it("guarda, lee y borra", () => {
    expect(readStored("folder")).toBeNull();
    writeStored("folder", "Lisboa");
    expect(readStored("folder")).toBe("Lisboa");
    writeStored("folder", null);
    expect(readStored("folder")).toBeNull();
  });

  it("lee JSON y da null si no hay o está roto", () => {
    writeStored("bien", '{"a":1}');
    writeStored("roto", "{a");
    expect(readStoredJson("bien")).toEqual({ a: 1 });
    expect(readStoredJson("roto")).toBeNull();
    expect(readStoredJson("nada")).toBeNull();
  });
});

it("sin almacenamiento, ni lee ni falla", () => {
  const denied = () => {
    throw new Error("SecurityError");
  };
  vi.stubGlobal("localStorage", { getItem: denied, setItem: denied, removeItem: denied });
  expect(readStored("folder")).toBeNull();
  expect(readStoredJson("folder")).toBeNull();
  expect(() => writeStored("folder", "Lisboa")).not.toThrow();
});
