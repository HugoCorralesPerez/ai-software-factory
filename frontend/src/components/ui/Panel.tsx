import type { ReactNode } from "react";

interface PanelProps {
  title?: string;
  /** Something short next to the title, such as how many there are. */
  note?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  /** Let the content touch the edges, for tables and code. */
  flush?: boolean;
}

export function Panel({
  title,
  note,
  actions,
  children,
  className = "",
  flush = false,
}: PanelProps) {
  return (
    <section aria-label={title} className={`glass flex min-w-0 animate-rise flex-col ${className}`}>
      {(title || actions) && (
        <header className="flex min-h-14 flex-wrap items-center gap-x-3 gap-y-2 px-5 pt-3 pb-2">
          {title && <h2 className="text-[1.0625rem]">{title}</h2>}
          {note !== undefined && <span className="text-sm text-faint">{note}</span>}
          {actions && <div className="ml-auto flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={flush ? "min-w-0 pb-1" : "min-w-0 px-5 pt-1 pb-5"}>{children}</div>
    </section>
  );
}

/** Figures side by side, separated by a hairline: they are read as one line of a ledger. */
export function Figures({ children }: { children: ReactNode }) {
  return (
    <dl className="glass grid animate-rise grid-cols-2 gap-px overflow-hidden md:grid-cols-[repeat(auto-fit,minmax(10rem,1fr))] max-md:[&>:last-child:nth-child(odd)]:col-span-2">
      {children}
    </dl>
  );
}

export function Figure({
  label,
  value,
  note,
}: {
  label: string;
  value: ReactNode;
  note?: ReactNode;
}) {
  return (
    <div className="flex flex-col px-5 py-4 shadow-[1px_0_0_var(--color-edge),0_1px_0_var(--color-edge)]">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="mt-1 text-[1.75rem] leading-none font-[560] tracking-tight">{value}</dd>
      {note && <dd className="mt-2 text-sm text-faint">{note}</dd>}
    </div>
  );
}
