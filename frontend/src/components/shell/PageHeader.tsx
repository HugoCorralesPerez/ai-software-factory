import { type ReactNode, useEffect } from "react";

export function PageHeader({
  title,
  above,
  children,
  actions,
}: {
  title: string;
  /** Where this page belongs, when it is not a section by itself. */
  above?: ReactNode;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  useEffect(() => {
    document.title = `${title} · AI Software Factory`;
  }, [title]);
  return (
    <header className="mb-7 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
      <div className="min-w-0">
        {above && <div className="mb-2 text-sm text-muted">{above}</div>}
        <h1 className="break-words">{title}</h1>
        {children && <div className="mt-2.5 text-muted">{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
