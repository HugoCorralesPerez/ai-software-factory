import { X } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";

import { Button } from "./Button";
import { Failure } from "./Feedback";

export function Dialog({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-label={title}
      onClose={onClose}
      closedby="any"
      className={`m-auto max-h-[88dvh] w-[calc(100%-2rem)] animate-rise overflow-hidden rounded-2xl border border-edge-strong bg-raised p-0 text-text shadow-2xl backdrop:bg-floor/75 backdrop:backdrop-blur-sm ${wide ? "max-w-5xl" : "max-w-lg"}`}
    >
      <div className="flex max-h-[88dvh] flex-col">
        <header className="flex items-center gap-4 border-b border-edge py-3 pr-3 pl-5">
          <h2 className="min-w-0 flex-1 truncate text-[1.0625rem]">{title}</h2>
          <button
            type="button"
            aria-label="Close"
            onClick={onClose}
            className="button button-quiet px-2.5"
          >
            <X aria-hidden />
          </button>
        </header>
        <div className="min-h-0 overflow-y-auto p-5">{children}</div>
      </div>
    </dialog>
  );
}

/** Ask before something that cannot be undone, or that stops work in progress. */
export function Confirm({
  title,
  children,
  action,
  busy = false,
  error,
  onConfirm,
  onClose,
}: {
  title: string;
  children: ReactNode;
  action: string;
  busy?: boolean;
  error?: unknown;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      <div className="flex flex-col gap-4">
        <div className="text-muted">{children}</div>
        {error !== undefined && error !== null && <Failure error={error} />}
        <div className="flex justify-end gap-2">
          <Button look="quiet" onClick={onClose}>
            Go back
          </Button>
          <Button look="danger" onClick={onConfirm} disabled={busy}>
            {action}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
