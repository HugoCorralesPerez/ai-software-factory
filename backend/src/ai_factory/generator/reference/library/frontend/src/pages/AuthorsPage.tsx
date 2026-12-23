import { useState } from "react";

import { useAuthors, useCreateAuthor, useDeleteAuthor, useUpdateAuthor } from "../api/authors";
import type { Author, AuthorInput } from "../api/types";
import { AuthorForm } from "../components/authors/AuthorForm";
import {
  Button,
  ConfirmDialog,
  DataTable,
  Dialog,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  RowActions,
} from "../components/ui";
import { errorMessage } from "../lib/http";

export function AuthorsPage() {
  const [editing, setEditing] = useState<Author | "new" | null>(null);
  const [deleting, setDeleting] = useState<Author | null>(null);

  const authors = useAuthors();
  const createAuthor = useCreateAuthor();
  const updateAuthor = useUpdateAuthor();
  const deleteAuthor = useDeleteAuthor();

  async function save(input: AuthorInput) {
    if (editing === "new") await createAuthor.mutateAsync(input);
    else if (editing) await updateAuthor.mutateAsync({ id: editing.id, input });
    setEditing(null);
  }

  function confirmDelete(author: Author) {
    deleteAuthor.mutate(author.id, { onSuccess: () => setDeleting(null) });
  }

  return (
    <>
      <PageHeader
        title="Authors"
        description="Maintain the list of authors that books refer to."
        actions={<Button onClick={() => setEditing("new")}>New author</Button>}
      />

      {authors.isPending && <LoadingState />}
      {authors.isError && (
        <ErrorState message={errorMessage(authors.error)} onRetry={() => authors.refetch()} />
      )}
      {authors.data && (
        <DataTable
          caption="Authors"
          rows={authors.data}
          rowKey={(author) => author.id}
          columns={[
            { header: "Name", render: (author) => author.name },
            { header: "Country", render: (author) => author.country ?? "—" },
          ]}
          actions={(author) => (
            <RowActions
              label={author.name}
              onEdit={() => setEditing(author)}
              onDelete={() => {
                deleteAuthor.reset();
                setDeleting(author);
              }}
            />
          )}
          empty={
            <EmptyState
              title="No authors yet"
              description="Add the first one to start registering books."
              action={<Button onClick={() => setEditing("new")}>New author</Button>}
            />
          }
        />
      )}

      {editing && (
        <Dialog
          title={editing === "new" ? "New author" : "Edit author"}
          onClose={() => setEditing(null)}
        >
          <AuthorForm
            initial={editing === "new" ? undefined : editing}
            onSubmit={save}
            onCancel={() => setEditing(null)}
          />
        </Dialog>
      )}
      {deleting && (
        <ConfirmDialog
          title="Delete author"
          message={`${deleting.name} will be deleted. This cannot be undone.`}
          busy={deleteAuthor.isPending}
          error={deleteAuthor.isError ? errorMessage(deleteAuthor.error) : undefined}
          onConfirm={() => confirmDelete(deleting)}
          onCancel={() => setDeleting(null)}
        />
      )}
    </>
  );
}
