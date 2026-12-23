import { useAuthorOptions } from "../../api/authors";
import type { Book, BookInput } from "../../api/types";
import { atLeast, firstError, maxLength, numeric, required, useForm } from "../../lib/form";
import { today } from "../../lib/format";
import { FormActions, SelectField, TextAreaField, TextField } from "../ui";

const STATUS_OPTIONS = [
  { value: "available", label: "Available" },
  { value: "borrowed", label: "Borrowed" },
  { value: "lost", label: "Lost" },
];

interface BookFormProps {
  /** Book to edit. Leave it out to create a new one. */
  initial?: Book;
  onSubmit: (input: BookInput) => Promise<unknown>;
  onCancel: () => void;
}

export function BookForm({ initial, onSubmit, onCancel }: BookFormProps) {
  const authorOptions = useAuthorOptions();
  const form = useForm({
    initial: {
      title: initial?.title ?? "",
      status: initial?.status ?? "available",
      price: initial ? String(initial.price) : "",
      acquired_on: initial?.acquired_on ?? today(),
      notes: initial?.notes ?? "",
      author_id: initial ? String(initial.author_id) : "",
    },
    validate: (values) => ({
      title: firstError(required(values.title, "Title"), maxLength(values.title, 160, "Title")),
      price: firstError(
        required(values.price, "Price"),
        numeric(values.price, "Price"),
        atLeast(values.price, 0, "Price"),
      ),
      acquired_on: required(values.acquired_on, "Acquired on"),
      notes: maxLength(values.notes, 2000, "Notes"),
      author_id: required(values.author_id, "Author"),
    }),
    submit: (values) =>
      onSubmit({
        title: values.title.trim(),
        status: values.status as BookInput["status"],
        price: Number(values.price),
        acquired_on: values.acquired_on,
        notes: values.notes.trim() || null,
        author_id: Number(values.author_id),
      }),
  });

  return (
    <form onSubmit={form.handleSubmit} noValidate className="space-y-4">
      <TextField label="Title" {...form.field("title")} />
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField label="Status" options={STATUS_OPTIONS} {...form.field("status")} />
        <TextField label="Price" type="number" step="0.01" {...form.field("price")} />
        <TextField label="Acquired on" type="date" {...form.field("acquired_on")} />
        <SelectField
          label="Author"
          options={authorOptions}
          placeholder="Select an author"
          {...form.field("author_id")}
        />
      </div>
      <TextAreaField label="Notes" {...form.field("notes")} />
      <FormActions submitting={form.submitting} error={form.error} onCancel={onCancel} />
    </form>
  );
}
