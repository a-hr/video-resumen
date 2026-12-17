import type { TextEl } from "../types";
import { box, fontFamily, mm, PT_MM } from "./geometry";

const JUSTIFY = { top: "flex-start", middle: "center", bottom: "flex-end" };

/** Un texto del libro; `variable` son las fuentes que tienen varios pesos. */
export function SpreadText({ el, dx, variable }: { el: TextEl; dx: number; variable: Set<string> }) {
  return (
    <div
      className="flex flex-col whitespace-pre"
      style={{
        ...box(el.rect, dx),
        fontFamily: fontFamily(el.font),
        fontSize: mm(el.size_pt * PT_MM),
        lineHeight: el.line_height,
        letterSpacing: `${el.tracking}em`,
        textAlign: el.align,
        justifyContent: JUSTIFY[el.valign],
        color: el.color,
        fontWeight: variable.has(el.font) && el.weight ? el.weight : "normal",
        fontSynthesis: "none",
      }}
    >
      {el.text.split("\n").map((line, i) => (
        <div key={i} style={{ marginRight: `${-el.tracking}em` }}>
          {line || "​"}
        </div>
      ))}
    </div>
  );
}
