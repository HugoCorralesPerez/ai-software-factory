import { Check, X } from "lucide-react";

import type { Tone } from "../../lib/states";

export const TONE_TEXT: Record<Tone, string> = {
  hot: "text-hot",
  ok: "text-ok",
  doubt: "text-doubt",
  bad: "text-bad",
  idle: "text-muted",
};

/** The sign of a state. It never travels alone: a label always says the same in words. */
export function Mark({ tone, size = 14 }: { tone: Tone; size?: number }) {
  const box = { width: size, height: size };
  switch (tone) {
    case "ok":
      return (
        <span
          aria-hidden
          style={box}
          className="inline-grid flex-none place-items-center rounded-full bg-ok-mark text-floor"
        >
          <Check size={size * 0.72} strokeWidth={3.4} />
        </span>
      );
    case "bad":
      return (
        <span
          aria-hidden
          style={box}
          className="inline-grid flex-none place-items-center rounded-full bg-bad-mark text-floor"
        >
          <X size={size * 0.72} strokeWidth={3.4} />
        </span>
      );
    case "hot":
      return (
        <span aria-hidden style={box} className="relative inline-grid flex-none place-items-center">
          <span className="absolute inset-0 animate-breathe rounded-full bg-hot/35" />
          <span className="size-1/2 rounded-full bg-hot" />
        </span>
      );
    case "doubt":
      return (
        <span
          aria-hidden
          style={box}
          className="hatched inline-block flex-none rounded-full border border-doubt-mark"
        />
      );
    default:
      return (
        <span
          aria-hidden
          style={box}
          className="inline-block flex-none rounded-full border-[1.5px] border-faint"
        />
      );
  }
}

export function Status({
  tone,
  label,
  className = "",
}: {
  tone: Tone;
  label: string;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-2 text-sm whitespace-nowrap ${TONE_TEXT[tone]} ${className}`}
    >
      <Mark tone={tone} />
      {label}
    </span>
  );
}
