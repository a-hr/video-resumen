import { useRef, useState } from "react";
import { clamp } from "@/shared/lib/math";
import { Button } from "@/shared/ui/Button";
import { Modal } from "@/shared/ui/Modal";
import { frameQuad, isTurned, MAX_TILT, PLAIN, quadPx, toPhoto } from "../lib/framing";
import { WarpedImage } from "../spread/images";
import type { Crop, PhotoEl, Quad } from "../types";
import { degrees, fromWindow, norm } from "./cropMath";
import { Dial } from "./Dial";

// Hacia dónde se mueve la foto con cada flecha
const ARROWS: Partial<Record<string, [number, number]>> = {
  ArrowLeft: [1, 0],
  ArrowRight: [-1, 0],
  ArrowUp: [0, 1],
  ArrowDown: [0, -1],
};

/**
 * Encuadre a mano: arrastrar mueve la foto dentro de su hueco; la rueda o la barra la acercan; se puede
 * girar sobre el centro, inclinar sobre cada eje y voltear. Nunca quedan esquinas vacías.
 */
export function CropEditor({
  el,
  saved,
  maxZoom,
  dpiMin,
  onSave,
  onClose,
}: {
  el: PhotoEl;
  saved: Crop | null;
  maxZoom: number;
  dpiMin: number;
  onSave: (crop: Crop | null) => void;
  onClose: () => void;
}) {
  const { width: W, height: H } = el.image;
  const slot = el.rect[2] / el.rect[3];
  const [crop, setCrop] = useState<Crop>(() =>
    el.crop_manual && saved ? { ...PLAIN, ...saved } : fromWindow(el, slot, W / H),
  );
  // Cuartos de vuelta y grados sueltos: la barra endereza y los botones giran de 90 en 90
  const [quarter, setQuarter] = useState(() => Math.round(crop.angle / 90));
  const fine = norm(crop.angle - quarter * 90);
  const [turning, setTurning] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const drag = useRef<{ px: number; py: number; quad: Quad } | null>(null);
  const { quad } = frameQuad(slot, W, H, crop);
  const [pw, ph] = quadPx(quad, W, H);
  const dpi = 25.4 * Math.min(pw / el.rect[2], ph / el.rect[3]);

  // Al girar, el centro se corre si hace falta, pero se recuerda el elegido: deshacer el giro lo devuelve
  const change = (next: (c: Crop) => Partial<Crop>) =>
    setCrop((c) => {
      const n = { ...c, ...next(c) };
      return { ...n, zoom: clamp(n.zoom, 1, maxZoom) };
    });
  const zoomTo = (zoom: number) => change(() => ({ zoom }));
  /** Lleva al centro del hueco el punto que ahora está en (u, v). */
  const center = (from: Quad, u: number, v: number) => {
    const [x, y] = toPhoto(from, u, v);
    setCrop((c) => {
      const at = frameQuad(slot, W, H, { ...c, x: clamp(x, 0, 1), y: clamp(y, 0, 1) });
      return { ...c, x: at.x, y: at.y }; // donde de verdad queda: si no, en el borde «patinaría»
    });
  };
  const rotate = (d: number) => {
    setQuarter((quarter + d + 4) % 4);
    change((c) => ({ angle: norm(c.angle + d * 90) }));
  };

  return (
    <Modal label={`Encuadre de ${el.photo_id}`} onClose={onClose}>
      <div className="flex max-h-[94vh] flex-col gap-4 overflow-y-auto p-5">
        <div className="flex items-baseline justify-between gap-6">
          <h3 className="font-semibold">Encuadre</h3>
          <p className="text-sm text-stone-500">Arrastra la foto · rueda o barra para acercar</p>
        </div>
        <div
          ref={frame}
          tabIndex={0}
          role="application"
          aria-label="Foto dentro de su hueco: flechas para moverla, más y menos para acercar"
          className="relative mx-auto cursor-grab touch-none overflow-hidden bg-stone-300 focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none active:cursor-grabbing"
          style={{ aspectRatio: slot, width: `min(80vw, 900px, calc((94vh - 20rem) * ${slot}))` }}
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId);
            drag.current = { px: e.clientX, py: e.clientY, quad };
          }}
          onPointerMove={(e) => {
            const d = drag.current;
            if (!d) return;
            const r = frame.current!.getBoundingClientRect();
            center(d.quad, 0.5 - (e.clientX - d.px) / r.width, 0.5 - (e.clientY - d.py) / r.height);
          }}
          onPointerUp={() => (drag.current = null)}
          onPointerCancel={() => (drag.current = null)}
          onWheel={(e) => zoomTo(crop.zoom * Math.exp(-e.deltaY / 500))}
          onKeyDown={(e) => {
            const step = ARROWS[e.key];
            if (step) {
              e.preventDefault();
              center(quad, 0.5 + step[0] * 0.02, 0.5 + step[1] * 0.02);
            } else if (e.key === "+") zoomTo(crop.zoom * 1.05);
            else if (e.key === "-") zoomTo(crop.zoom / 1.05);
          }}
        >
          <WarpedImage src={el.image.work} quad={quad} alt={el.photo_id} />
          {/* Al girar, rejilla más fina: ayuda a poner recto el horizonte o una fachada */}
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 grid"
            style={{ gridTemplate: `repeat(${turning ? 9 : 3}, 1fr) / repeat(${turning ? 9 : 3}, 1fr)` }}
          >
            {Array.from({ length: turning ? 81 : 9 }, (_, i) => (
              <span key={i} className={`border ${turning ? "border-white/35" : "border-white/25"}`} />
            ))}
          </div>
        </div>
        <div
          className="grid gap-x-8 gap-y-2.5 md:grid-cols-2"
          onPointerUp={() => setTurning(false)}
          onBlur={() => setTurning(false)}
        >
          <Dial
            label="Acercar"
            value={crop.zoom}
            min={1}
            max={maxZoom}
            step={0.01}
            text={`× ${crop.zoom.toLocaleString("es-ES", { maximumFractionDigits: 2 })}`}
            rest={1}
            onChange={zoomTo}
          />
          <Dial
            label="Enderezar"
            title="Gira la foto sobre su centro"
            value={fine}
            min={-45}
            max={45}
            step={0.1}
            text={degrees(fine)}
            onChange={(v) => {
              setTurning(true);
              change(() => ({ angle: norm(quarter * 90 + v) }));
            }}
          />
          <Dial
            label="Eje vertical"
            title="Inclina la foto sobre su eje vertical, como una puerta: corrige una fachada vista de lado"
            value={crop.yaw}
            min={-MAX_TILT}
            max={MAX_TILT}
            step={0.5}
            text={degrees(crop.yaw)}
            onChange={(yaw) => {
              setTurning(true);
              change(() => ({ yaw }));
            }}
          />
          <Dial
            label="Eje horizontal"
            title="Inclina la foto sobre su eje horizontal: corrige un edificio que parece caerse hacia atrás"
            value={crop.pitch}
            min={-MAX_TILT}
            max={MAX_TILT}
            step={0.5}
            text={degrees(crop.pitch)}
            onChange={(pitch) => {
              setTurning(true);
              change(() => ({ pitch }));
            }}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            onClick={() => rotate(-1)}
            title="Girar 90° a la izquierda"
            aria-label="Girar 90 grados a la izquierda"
          >
            ↺ 90°
          </Button>
          <Button
            variant="secondary"
            onClick={() => rotate(1)}
            title="Girar 90° a la derecha"
            aria-label="Girar 90 grados a la derecha"
          >
            ↻ 90°
          </Button>
          <Button
            variant={crop.flip_x ? "primary" : "secondary"}
            aria-pressed={crop.flip_x}
            onClick={() => change((c) => ({ flip_x: !c.flip_x }))}
            title="Voltear sobre el eje vertical (izquierda ↔ derecha)"
          >
            ⇋ Espejo
          </Button>
          <Button
            variant={crop.flip_y ? "primary" : "secondary"}
            aria-pressed={crop.flip_y}
            onClick={() => change((c) => ({ flip_y: !c.flip_y }))}
            title="Voltear sobre el eje horizontal (arriba ↕ abajo)"
          >
            ⥮ Arriba-abajo
          </Button>
          {isTurned(crop) && (
            <Button
              variant="ghost"
              onClick={() => {
                setQuarter(0);
                change(() => PLAIN);
              }}
            >
              Quitar giros
            </Button>
          )}
          <span
            className={`ml-auto text-sm tabular-nums ${dpi < dpiMin ? "font-medium text-warn" : "text-stone-500"}`}
          >
            {Math.round(dpi)} ppp{dpi < dpiMin && " · se verá borrosa"}
          </span>
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          {el.crop_manual && (
            <Button variant="ghost" className="mr-auto" onClick={() => onSave(null)}>
              Volver al automático
            </Button>
          )}
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button onClick={() => onSave(crop)}>Guardar encuadre</Button>
        </div>
      </div>
    </Modal>
  );
}
