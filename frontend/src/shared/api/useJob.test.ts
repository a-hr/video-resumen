import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Job } from "../types";
import { followJob } from "./useJob";

class FakeEvents {
  static last: FakeEvents;
  closed = false;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;

  constructor() {
    FakeEvents.last = this;
  }
  send(job: Partial<Job>) {
    this.onmessage?.({ data: JSON.stringify(job) });
  }
  close() {
    this.closed = true;
  }
}

const serve = (...answers: [number, object][]) => {
  const fetch = vi.fn(() => {
    const [status, body] = answers.length > 1 ? answers.shift()! : answers[0]!;
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
};

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("EventSource", FakeEvents);
});
afterEach(() => vi.useRealTimers());

it("sigue el trabajo por SSE hasta que termina", () => {
  const onChange = vi.fn();
  followJob("a", onChange);
  FakeEvents.last.send({ status: "running", progress: 0.5 });
  expect(FakeEvents.last.closed).toBe(false);
  FakeEvents.last.send({ status: "done", progress: 1 });
  expect(FakeEvents.last.closed).toBe(true);
  expect(onChange).toHaveBeenCalledTimes(2);
});

it("si se corta la conexión, pregunta cada poco hasta que termina", async () => {
  const fetch = serve(
    [200, { status: "running", progress: 0.6 }],
    [502, {}],
    [200, { status: "done", progress: 1 }],
  );
  const onChange = vi.fn();
  followJob("a", onChange);
  FakeEvents.last.onerror?.();
  await vi.runAllTimersAsync();
  expect(fetch).toHaveBeenCalledTimes(3);
  expect(onChange).toHaveBeenLastCalledWith({ status: "done", progress: 1 });
});

it("si la API se ha reiniciado y ya no lo conoce, se da por interrumpido", async () => {
  serve([404, { detail: "Trabajo desconocido" }]);
  const onChange = vi.fn();
  followJob("a", onChange);
  FakeEvents.last.onerror?.();
  await vi.runAllTimersAsync();
  expect(onChange).toHaveBeenCalledOnce();
  expect(onChange.mock.calls[0]?.[0]).toMatchObject({ status: "error" });
});

it("al dejar de seguirlo, ya no avisa", async () => {
  serve([200, { status: "done" }]);
  const onChange = vi.fn();
  const stop = followJob("a", onChange);
  FakeEvents.last.onerror?.();
  stop();
  await vi.runAllTimersAsync();
  expect(onChange).not.toHaveBeenCalled();
});
