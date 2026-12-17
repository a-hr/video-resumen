import { afterEach, describe, expect, it, vi } from "vitest";
import { isNotFound, isUnreachable, post, request, untilReachable } from "./http";

const answer = (status: number, body: unknown) =>
  vi.fn<typeof fetch>(() =>
    Promise.resolve(new Response(typeof body === "string" ? body : JSON.stringify(body), { status })),
  );

afterEach(() => vi.useRealTimers());

describe("request", () => {
  it("devuelve el JSON", async () => {
    vi.stubGlobal("fetch", answer(200, [1, 2]));
    expect(await request("/api/x")).toEqual([1, 2]);
  });

  it("sin red, lo dice en español", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))),
    );
    const error = await request("/api/x").catch((e: unknown) => e);
    expect(isUnreachable(error)).toBe(true);
    expect(error).toHaveProperty("message", "No se puede hablar con la app. ¿Sigue en marcha?");
  });

  it("el 502 del proxy de Vite es que la API no ha arrancado", async () => {
    vi.stubGlobal("fetch", answer(502, ""));
    expect(isUnreachable(await request("/api/x").catch((e: unknown) => e))).toBe(true);
  });

  it("enseña el detalle del servidor y guarda el estado", async () => {
    vi.stubGlobal("fetch", answer(404, { detail: "La carpeta aún no está analizada" }));
    const error = await request("/api/x").catch((e: unknown) => e);
    expect(isNotFound(error)).toBe(true);
    expect(error).toHaveProperty("message", "La carpeta aún no está analizada");
  });

  it("une los motivos de un 422", async () => {
    vi.stubGlobal(
      "fetch",
      answer(422, { detail: [{ msg: "Falta la canción" }, { msg: "Duración no válida" }] }),
    );
    await expect(request("/api/x")).rejects.toThrow("Falta la canción · Duración no válida");
  });

  it.each(["Internal Server Error", "", { detail: [] }, "null"])(
    "sin detalle útil (%j), el número",
    async (body) => {
      vi.stubGlobal("fetch", answer(500, body));
      await expect(request("/api/x")).rejects.toThrow("Error 500");
    },
  );
});

it("post manda JSON solo si hay cuerpo", async () => {
  const fetch = answer(200, {});
  vi.stubGlobal("fetch", fetch);
  await post("/api/x", { a: 1 });
  await post("/api/x");
  expect(fetch.mock.calls[0]?.[1]).toEqual({
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: '{"a":1}',
  });
  expect(fetch.mock.calls[1]?.[1]).toEqual({ method: "POST" });
});

describe("untilReachable", () => {
  it("insiste mientras la API no conteste", async () => {
    vi.useFakeTimers();
    let calls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => (++calls < 3 ? Promise.reject(new TypeError()) : answer(200, '"ok"')("/"))),
    );
    const onWait = vi.fn();
    const got = untilReachable(() => request("/api/x"), { signal: new AbortController().signal, onWait });
    await vi.runAllTimersAsync();
    expect(await got).toBe("ok");
    expect(onWait).toHaveBeenCalledTimes(2);
  });

  it("no insiste con los demás errores", async () => {
    const fetch = answer(500, "");
    vi.stubGlobal("fetch", fetch);
    const { signal } = new AbortController();
    await expect(untilReachable(() => request("/api/x"), { signal })).rejects.toThrow("Error 500");
    expect(fetch).toHaveBeenCalledOnce();
  });

  it("deja de insistir si se cancela", async () => {
    vi.useFakeTimers();
    const fetch = answer(502, "");
    vi.stubGlobal("fetch", fetch);
    const stop = new AbortController();
    const got = untilReachable(() => request("/api/x"), { signal: stop.signal }).catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(100);
    stop.abort();
    await vi.runAllTimersAsync();
    expect(isUnreachable(await got)).toBe(true);
    expect(fetch).toHaveBeenCalledOnce();
  });
});
