/** Barra con su valor; tocar el valor la devuelve a su sitio. */
export function Dial({
  label,
  title,
  value,
  min,
  max,
  step,
  text,
  rest = 0,
  onChange,
}: {
  label: string;
  title?: string;
  value: number;
  min: number;
  max: number;
  step: number;
  text: string;
  rest?: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="flex items-center gap-3 text-sm" title={title}>
      <span className="w-24 flex-none">{label}</span>
      <input
        type="range"
        aria-label={label}
        aria-valuetext={text}
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="min-w-0 flex-1 accent-accent"
      />
      <button
        type="button"
        title="Volver al valor inicial"
        aria-label={`${label}: ${text}. Volver al valor inicial`}
        onClick={() => onChange(rest)}
        className="w-14 flex-none text-right text-stone-500 tabular-nums hover:text-accent"
      >
        {text}
      </button>
    </div>
  );
}
