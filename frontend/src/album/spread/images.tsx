import { useLayoutEffect, useRef } from "react";
import { cssWarp, quadBounds } from "../lib/framing";
import type { Quad, Rect } from "../types";

/** Imagen recortada dentro de su marco: la ventana `crop` (normalizada) llena el contenedor. */
export function CroppedImage({ src, crop, alt }: { src: string; crop: Rect; alt: string }) {
  const [cx, cy, cw, ch] = crop;
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      draggable={false}
      className="pointer-events-none absolute max-w-none select-none"
      style={{
        width: `${100 / cw}%`,
        height: `${100 / ch}%`,
        left: `${(-100 * cx) / cw}%`,
        top: `${(-100 * cy) / ch}%`,
      }}
    />
  );
}

/** Foto girada o inclinada: llena su marco con el cuadrilátero `quad`. */
export function WarpedImage({ src, quad, alt }: { src: string; quad: Quad; alt: string }) {
  const ref = useRef<HTMLImageElement>(null);
  const [, , w, h] = quadBounds(quad);
  useLayoutEffect(() => {
    const im = ref.current!;
    const frame = im.parentElement!;
    const place = () => {
      const [fw, fh] = [frame.clientWidth, frame.clientHeight];
      if (fw && fh) im.style.transform = cssWarp(quad, fw, fh, fw / w, fh / h);
    };
    place();
    const ro = new ResizeObserver(place);
    ro.observe(frame);
    return () => ro.disconnect();
  }, [quad, w, h]);
  return (
    <img
      ref={ref}
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      draggable={false}
      className="pointer-events-none absolute top-0 left-0 max-w-none origin-top-left select-none"
      style={{ width: `${100 / w}%`, height: `${100 / h}%` }}
    />
  );
}
