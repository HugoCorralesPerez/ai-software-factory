import type { ReactNode } from "react";

export interface Bar {
  key: string;
  label: ReactNode;
  value: number;
  /** The value as it is read. */
  text: string;
  note?: string;
}

/** Amounts of one kind, compared by length. Every bar says its value, so there is no axis. */
export function Bars({ label, bars }: { label: string; bars: Bar[] }) {
  const most = Math.max(...bars.map((bar) => bar.value), 0) || 1;
  return (
    <dl aria-label={label} className="flex flex-col gap-3.5">
      {bars.map((bar) => (
        <div key={bar.key}>
          <div className="flex items-baseline justify-between gap-4 text-sm">
            <dt className="min-w-0 truncate">{bar.label}</dt>
            <dd className="tabular flex-none text-muted">
              {bar.text}
              {bar.note && <span className="text-faint">, {bar.note}</span>}
            </dd>
          </div>
          <div className="mt-1.5 h-2 rounded-r-[4px] bg-edge" aria-hidden>
            <div
              className="h-full rounded-r-[4px] bg-[#3f9fb5] transition-[width] duration-700"
              style={{ width: `${Math.max(0.6, (100 * bar.value) / most)}%` }}
            />
          </div>
        </div>
      ))}
    </dl>
  );
}
