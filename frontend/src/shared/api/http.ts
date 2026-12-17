/** Error de la API con un mensaje que se puede enseñar. `status` es 0 si ni siquiera contestó. */
export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const UNREACHABLE = "No se puede hablar con la app. ¿Sigue en marcha?";
// Lo que contesta el proxy de Vite cuando la API aún no ha arrancado
const GATEWAY = [502, 503, 504];

export const isUnreachable = (e: unknown) => e instanceof ApiError && e.status === 0;
export const isNotFound = (e: unknown) => e instanceof ApiError && e.status === 404;
export const messageOf = (e: unknown) => (e instanceof Error ? e.message : String(e));
export const unreachable = () => new ApiError(UNREACHABLE, 0);

/** El error de una respuesta: `detail` es un texto o, si no valida la petición, una lista de motivos. */
export function errorFrom(status: number, body: string): ApiError {
  if (GATEWAY.includes(status)) return unreachable();
  return new ApiError(detailOf(body) ?? `Error ${status}`, status);
}

function detailOf(body: string): string | null {
  try {
    const { detail } = JSON.parse(body) as { detail?: string | { msg?: string }[] };
    if (typeof detail === "string") return detail || null;
    if (!Array.isArray(detail)) return null;
    return (
      detail
        .map((d) => d.msg)
        .filter(Boolean)
        .join(" · ") || null
    );
  } catch {
    return null;
  }
}

export async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    throw unreachable();
  }
  if (!res.ok) throw errorFrom(res.status, await res.text().catch(() => ""));
  return res.json() as Promise<T>;
}

const withBody = <T>(method: "POST" | "PUT", url: string, body: unknown) =>
  request<T>(url, {
    method,
    ...(body !== undefined && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });

export const post = <T>(url: string, body?: unknown) => withBody<T>("POST", url, body);
export const put = <T>(url: string, body: unknown) => withBody<T>("PUT", url, body);
export const del = <T>(url: string) => request<T>(url, { method: "DELETE" });
export const enc = encodeURIComponent;

const WAITS_MS = [500, 1000, 2000, 4000];

/** Repite la petición, cada vez más espaciada, mientras la API no conteste. Cualquier otro error se lanza. */
export async function untilReachable<T>(
  call: () => Promise<T>,
  { signal, onWait }: { signal: AbortSignal; onWait?: () => void },
): Promise<T> {
  for (let n = 0; ; n++) {
    try {
      return await call();
    } catch (e) {
      if (!isUnreachable(e) || signal.aborted) throw e;
      onWait?.();
      const wait = WAITS_MS[Math.min(n, WAITS_MS.length - 1)];
      await new Promise((resolve) => setTimeout(resolve, wait));
      if (signal.aborted) throw e;
    }
  }
}
