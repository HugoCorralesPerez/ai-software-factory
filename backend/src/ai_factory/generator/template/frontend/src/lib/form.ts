import { type ChangeEvent, type FormEvent, useState } from "react";

import { ApiError, errorMessage } from "./http";

/** Inputs hold text, whatever the type of the field; checkboxes hold booleans. */
type FormValues = Record<string, string | boolean>;
type FormErrors<V> = { [K in keyof V]?: string | undefined };
type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

interface FormOptions<V extends FormValues> {
  initial: V;
  /** Message for each invalid field; `undefined` or a missing key means valid. */
  validate: (values: V) => FormErrors<V>;
  submit: (values: V) => Promise<unknown>;
}

/** State of a form: values, validation, submission and errors reported by the API. */
export function useForm<V extends FormValues>({ initial, validate, submit }: FormOptions<V>) {
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState<FormErrors<V>>({});
  const [error, setError] = useState<string>();
  const [submitting, setSubmitting] = useState(false);

  /** Props for TextField, SelectField and TextAreaField. */
  function field(name: keyof V & string) {
    return {
      name,
      value: String(values[name]),
      error: errors[name],
      onChange: (event: ChangeEvent<Control>) => {
        const { value } = event.target;
        setValues((current) => ({ ...current, [name]: value }));
      },
    };
  }

  /** Props for CheckboxField. */
  function checkbox(name: keyof V & string) {
    return {
      name,
      checked: Boolean(values[name]),
      onChange: (event: ChangeEvent<HTMLInputElement>) => {
        const { checked } = event.target;
        setValues((current) => ({ ...current, [name]: checked }));
      },
    };
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    setError(undefined);
    if (Object.values(found).some(Boolean)) return;
    setSubmitting(true);
    try {
      await submit(values);
    } catch (failure) {
      if (failure instanceof ApiError) setErrors(failure.fieldErrors as FormErrors<V>);
      setError(errorMessage(failure));
    } finally {
      setSubmitting(false);
    }
  }

  return { values, field, checkbox, handleSubmit, submitting, error };
}

/** The first message found, so that rules can be listed in order of importance. */
export function firstError(...messages: (string | undefined)[]): string | undefined {
  return messages.find(Boolean);
}

export function required(value: string, label: string): string | undefined {
  return value.trim() ? undefined : `${label} is required`;
}

export function maxLength(value: string, limit: number, label: string): string | undefined {
  return value.length > limit ? `${label} must have at most ${limit} characters` : undefined;
}

export function numeric(value: string, label: string): string | undefined {
  return value && Number.isNaN(Number(value)) ? `${label} must be a number` : undefined;
}

export function wholeNumber(value: string, label: string): string | undefined {
  return value && !Number.isInteger(Number(value)) ? `${label} must be a whole number` : undefined;
}

export function atLeast(value: string, limit: number, label: string): string | undefined {
  return value && Number(value) < limit ? `${label} must be at least ${limit}` : undefined;
}

export function atMost(value: string, limit: number, label: string): string | undefined {
  return value && Number(value) > limit ? `${label} must be at most ${limit}` : undefined;
}
