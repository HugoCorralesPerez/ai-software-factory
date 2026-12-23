import {
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
  useId,
} from "react";

import { Button } from "./button";

const CONTROL =
  "min-h-10 w-full rounded-lg border border-line bg-surface px-3 text-sm aria-invalid:border-negative";

interface FieldProps {
  label: string;
  error?: string | undefined;
  hint?: string;
}

interface ControlProps {
  id: string;
  "aria-invalid": boolean;
  "aria-describedby": string | undefined;
}

function Field({
  label,
  error,
  hint,
  children,
}: FieldProps & { children: (props: ControlProps) => ReactNode }) {
  const id = useId();
  const message = error ?? hint;
  const messageId = `${id}-message`;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      {children({
        id,
        "aria-invalid": Boolean(error),
        "aria-describedby": message ? messageId : undefined,
      })}
      {message && (
        <p id={messageId} className={`text-xs ${error ? "text-negative" : "text-muted"}`}>
          {message}
        </p>
      )}
    </div>
  );
}

type TextFieldProps = FieldProps & Omit<InputHTMLAttributes<HTMLInputElement>, "id">;

/** Labelled input. Use `type` for numbers, dates and months. */
export function TextField({ label, error, hint, ...input }: TextFieldProps) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(props) => <input className={CONTROL} {...input} {...props} />}
    </Field>
  );
}

type TextAreaFieldProps = FieldProps & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "id">;

export function TextAreaField({ label, error, hint, ...textarea }: TextAreaFieldProps) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(props) => <textarea rows={3} className={`${CONTROL} py-2`} {...textarea} {...props} />}
    </Field>
  );
}

export interface Option {
  value: string;
  label: string;
}

type SelectFieldProps = FieldProps &
  Omit<SelectHTMLAttributes<HTMLSelectElement>, "id"> & {
    options: Option[];
    /** Text of the empty choice. Leave it out when a value is always selected. */
    placeholder?: string;
  };

export function SelectField({
  label,
  error,
  hint,
  options,
  placeholder,
  ...select
}: SelectFieldProps) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(props) => (
        <select className={CONTROL} {...select} {...props}>
          {placeholder !== undefined && <option value="">{placeholder}</option>}
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

type CheckboxFieldProps = { label: string } & Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "id" | "type"
>;

export function CheckboxField({ label, ...input }: CheckboxFieldProps) {
  const id = useId();
  return (
    <div className="flex min-h-10 items-center gap-2">
      <input id={id} type="checkbox" className="size-4 accent-accent" {...input} />
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
    </div>
  );
}

interface FormActionsProps {
  submitting: boolean;
  /** Message about the whole form, for example an error answered by the API. */
  error?: string | undefined;
  onCancel: () => void;
}

/** Error message, Cancel and Save buttons at the end of a form. */
export function FormActions({ submitting, error, onCancel }: FormActionsProps) {
  return (
    <div className="space-y-4 pt-2">
      {error && (
        <p role="alert" className="rounded-lg bg-sunken px-3 py-2 text-sm text-negative">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={submitting}>
          {submitting ? "Saving…" : "Save"}
        </Button>
      </div>
    </div>
  );
}

/** Responsive row of controls placed above a table. */
export function FilterBar({ children }: { children: ReactNode }) {
  return (
    <search
      aria-label="Filters"
      className="grid gap-4 rounded-xl border border-line bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4"
    >
      {children}
    </search>
  );
}
