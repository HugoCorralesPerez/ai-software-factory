import type { UseQueryResult } from "@tanstack/react-query";
import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { ApiError, messageOf } from "../../api/client";
import { Button } from "./Button";

export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-start gap-1 py-6">
      <p className="font-[560]">{title}</p>
      {children && <div className="max-w-prose text-sm text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/** Something went wrong, in the words of whoever knows why. */
export function Failure({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const details = error instanceof ApiError ? error.errors : [];
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-xl border border-bad-mark/45 bg-bad-mark/10 px-4 py-3 text-sm"
    >
      <TriangleAlert aria-hidden className="mt-0.5 size-4 flex-none text-bad" />
      <div className="min-w-0 flex-1">
        <p>{messageOf(error)}</p>
        {details.length > 0 && (
          <ul className="mt-1 list-disc pl-4 text-muted">
            {details.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
      </div>
      {onRetry && (
        <Button look="quiet" onClick={onRetry} className="-my-1.5">
          Try again
        </Button>
      )}
    </div>
  );
}

export function Loading({ lines = 4 }: { lines?: number }) {
  return (
    <output aria-label="Loading" className="flex flex-col gap-3 py-2">
      {Array.from({ length: lines }, (_, i) => (
        <span
          key={i}
          className="h-3.5 animate-pulse rounded bg-edge"
          style={{ width: `${92 - ((i * 23) % 47)}%` }}
        />
      ))}
    </output>
  );
}

/** The three moments of anything that is read from the API. */
export function Loaded<T>({
  from,
  children,
  lines,
}: {
  from: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  lines?: number;
}) {
  if (from.data !== undefined) return children(from.data);
  if (from.isError) return <Failure error={from.error} onRetry={() => void from.refetch()} />;
  return <Loading lines={lines} />;
}
