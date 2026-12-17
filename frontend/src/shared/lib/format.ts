export function fmtTime(seconds: number): string {
  const t = Math.round(seconds);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

/** Fecha y hora del reloj de la foto (sin su desfase horario), como en el álbum impreso. */
export function fmtDate(iso: string): string {
  const wall = new Date(iso.slice(0, 19));
  return wall.toLocaleString("es-ES", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
