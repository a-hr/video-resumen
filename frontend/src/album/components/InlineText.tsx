import { useState } from "react";
import { inputLook } from "@/shared/ui/Field";

/**
 * Texto editable en su sitio. Guardar vacío o igual al automático = volver al automático
 * (`onSave(null)`), salvo con `allowEmpty`, donde vacío significa «sin texto».
 */
export function InlineText({
  value,
  auto,
  label,
  placeholder,
  allowEmpty,
  block,
  onSave,
}: {
  value: string;
  auto: string;
  label: string;
  placeholder?: string;
  allowEmpty?: boolean;
  block?: boolean;
  onSave: (v: string | null) => void;
}) {
  const [text, setText] = useState(value);
  const [saved, setSaved] = useState(value);
  if (value !== saved) {
    setSaved(value);
    setText(value);
  }
  const save = () => {
    const v = text.trim();
    if (v === value) return setText(value);
    onSave(v === auto || (!v && !allowEmpty) ? null : v);
  };
  return (
    <input
      aria-label={label}
      title={label}
      value={text}
      maxLength={120}
      placeholder={placeholder ?? (auto || "Sin texto")}
      onChange={(e) => setText(e.target.value)}
      onBlur={save}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.currentTarget.blur();
        if (e.key === "Escape") {
          e.stopPropagation();
          setText(value);
        }
      }}
      className={
        block
          ? `${inputLook} px-2.5 py-1.5`
          : "field-sizing-content min-w-24 rounded-md bg-transparent px-1 py-0.5 -mx-1 placeholder:text-stone-400 hover:bg-stone-200/60 focus:bg-white focus:ring-2 focus:ring-accent focus:outline-none dark:hover:bg-stone-800 dark:focus:bg-stone-900"
      }
    />
  );
}
