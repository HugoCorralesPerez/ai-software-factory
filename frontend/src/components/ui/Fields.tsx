import {
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
  useId,
} from "react";

interface Labelled {
  label: string;
  hint?: ReactNode;
  error?: string;
}

function Shell({
  id,
  label,
  hint,
  error,
  children,
}: Labelled & { id: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-[560]">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-note`} className="text-sm text-bad">
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-note`} className="text-sm text-faint">
            {hint}
          </p>
        )
      )}
    </div>
  );
}

function described(id: string, { hint, error }: Labelled) {
  return {
    id,
    "aria-describedby": hint || error ? `${id}-note` : undefined,
    "aria-invalid": error ? true : undefined,
  };
}

type Native<T> = Omit<T, "id" | "className">;

export function TextField({
  label,
  hint,
  error,
  ...rest
}: Labelled & Native<InputHTMLAttributes<HTMLInputElement>>) {
  const id = useId();
  return (
    <Shell id={id} label={label} hint={hint} error={error}>
      <input className="field" {...described(id, { label, hint, error })} {...rest} />
    </Shell>
  );
}

export function TextArea({
  label,
  hint,
  error,
  ...rest
}: Labelled & Native<TextareaHTMLAttributes<HTMLTextAreaElement>>) {
  const id = useId();
  return (
    <Shell id={id} label={label} hint={hint} error={error}>
      <textarea
        className="field resize-y leading-relaxed"
        {...described(id, { label, hint, error })}
        {...rest}
      />
    </Shell>
  );
}

export function SelectField({
  label,
  hint,
  error,
  children,
  ...rest
}: Labelled & Native<SelectHTMLAttributes<HTMLSelectElement>>) {
  const id = useId();
  return (
    <Shell id={id} label={label} hint={hint} error={error}>
      <select className="field" {...described(id, { label, hint, error })} {...rest}>
        {children}
      </select>
    </Shell>
  );
}

export function SwitchField({
  label,
  hint,
  checked,
  onChange,
}: Labelled & { checked: boolean; onChange: (checked: boolean) => void }) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <button
        type="button"
        role="switch"
        id={id}
        aria-checked={checked}
        aria-labelledby={`${id}-label`}
        aria-describedby={hint ? `${id}-note` : undefined}
        className="switch mt-0.5"
        onClick={() => onChange(!checked)}
      />
      <div className="min-w-0">
        <label id={`${id}-label`} htmlFor={id} className="cursor-pointer text-sm font-[560]">
          {label}
        </label>
        {hint && (
          <p id={`${id}-note`} className="text-sm text-faint">
            {hint}
          </p>
        )}
      </div>
    </div>
  );
}
