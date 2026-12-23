import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "danger" | "ghost";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-on-accent hover:bg-accent-strong",
  secondary: "border border-line bg-surface hover:bg-sunken",
  danger: "bg-negative text-white hover:opacity-90 dark:text-black",
  ghost: "text-muted hover:bg-sunken hover:text-ink",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

export function Button({ variant = "primary", className = "", ...props }: ButtonProps) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  );
}

interface RowActionsProps {
  /** Text that identifies the record, read by screen readers. */
  label: string;
  onEdit?: () => void;
  onDelete?: () => void;
}

/** Edit and delete buttons at the end of a table row. */
export function RowActions({ label, onEdit, onDelete }: RowActionsProps) {
  return (
    <div className="flex justify-end gap-1">
      {onEdit && (
        <Button variant="ghost" className="px-3" aria-label={`Edit ${label}`} onClick={onEdit}>
          Edit
        </Button>
      )}
      {onDelete && (
        <Button
          variant="ghost"
          className="px-3 hover:text-negative"
          aria-label={`Delete ${label}`}
          onClick={onDelete}
        >
          Delete
        </Button>
      )}
    </div>
  );
}
