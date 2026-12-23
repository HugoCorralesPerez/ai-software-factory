import type { Author, AuthorInput } from "../../api/types";
import { firstError, maxLength, required, useForm } from "../../lib/form";
import { FormActions, TextField } from "../ui";

interface AuthorFormProps {
  /** Author to edit. Leave it out to create a new one. */
  initial?: Author;
  onSubmit: (input: AuthorInput) => Promise<unknown>;
  onCancel: () => void;
}

export function AuthorForm({ initial, onSubmit, onCancel }: AuthorFormProps) {
  const form = useForm({
    initial: {
      name: initial?.name ?? "",
      country: initial?.country ?? "",
    },
    validate: (values) => ({
      name: firstError(required(values.name, "Name"), maxLength(values.name, 120, "Name")),
      country: maxLength(values.country, 60, "Country"),
    }),
    submit: (values) =>
      onSubmit({
        name: values.name.trim(),
        country: values.country.trim() || null,
      }),
  });

  return (
    <form onSubmit={form.handleSubmit} noValidate className="space-y-4">
      <TextField label="Name" {...form.field("name")} />
      <TextField label="Country" {...form.field("country")} />
      <FormActions submitting={form.submitting} error={form.error} onCancel={onCancel} />
    </form>
  );
}
