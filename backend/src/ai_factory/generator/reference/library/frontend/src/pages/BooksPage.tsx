import { useState } from "react";

import { useAuthorNames, useAuthorOptions } from "../api/authors";
import { useBooks, useCreateBook, useDeleteBook, useUpdateBook } from "../api/books";
import type { Book, BookFilters, BookInput } from "../api/types";
import { BookForm } from "../components/books/BookForm";
import {
  Button,
  ConfirmDialog,
  DataTable,
  Dialog,
  EmptyState,
  ErrorState,
  FilterBar,
  LoadingState,
  PageHeader,
  RowActions,
  SelectField,
  TextField,
} from "../components/ui";
import { formatDate, formatMoney, humanize } from "../lib/format";
import { errorMessage } from "../lib/http";

const STATUS_OPTIONS = [
  { value: "available", label: "Available" },
  { value: "borrowed", label: "Borrowed" },
  { value: "lost", label: "Lost" },
];

export function BooksPage() {
  const [filters, setFilters] = useState<BookFilters>({});
  const [editing, setEditing] = useState<Book | "new" | null>(null);
  const [deleting, setDeleting] = useState<Book | null>(null);

  const books = useBooks(filters);
  const createBook = useCreateBook();
  const updateBook = useUpdateBook();
  const deleteBook = useDeleteBook();
  const authorOptions = useAuthorOptions();
  const authorName = useAuthorNames();

  function changeFilter(name: keyof BookFilters, value: string) {
    setFilters((current) => ({ ...current, [name]: value || undefined }));
  }

  async function save(input: BookInput) {
    if (editing === "new") await createBook.mutateAsync(input);
    else if (editing) await updateBook.mutateAsync({ id: editing.id, input });
    setEditing(null);
  }

  function confirmDelete(book: Book) {
    deleteBook.mutate(book.id, { onSuccess: () => setDeleting(null) });
  }

  return (
    <>
      <PageHeader
        title="Books"
        description="Register books, find them with filters, and correct or remove them."
        actions={<Button onClick={() => setEditing("new")}>New book</Button>}
      />

      <FilterBar>
        <SelectField
          label="Status"
          options={STATUS_OPTIONS}
          placeholder="All"
          value={filters.status ?? ""}
          onChange={(event) => changeFilter("status", event.target.value)}
        />
        <SelectField
          label="Author"
          options={authorOptions}
          placeholder="All"
          value={filters.author_id ?? ""}
          onChange={(event) => changeFilter("author_id", event.target.value)}
        />
        <TextField
          label="Acquired on from"
          type="date"
          value={filters.acquired_on_from ?? ""}
          onChange={(event) => changeFilter("acquired_on_from", event.target.value)}
        />
        <TextField
          label="Acquired on to"
          type="date"
          value={filters.acquired_on_to ?? ""}
          onChange={(event) => changeFilter("acquired_on_to", event.target.value)}
        />
        <TextField
          label="Title contains"
          value={filters.title_contains ?? ""}
          onChange={(event) => changeFilter("title_contains", event.target.value)}
        />
      </FilterBar>

      {books.isPending && <LoadingState />}
      {books.isError && (
        <ErrorState message={errorMessage(books.error)} onRetry={() => books.refetch()} />
      )}
      {books.data && (
        <DataTable
          caption="Books"
          rows={books.data}
          rowKey={(book) => book.id}
          columns={[
            { header: "Title", render: (book) => book.title },
            { header: "Author", render: (book) => authorName(book.author_id) },
            { header: "Status", render: (book) => humanize(book.status) },
            { header: "Acquired on", render: (book) => formatDate(book.acquired_on) },
            { header: "Price", align: "right", render: (book) => formatMoney(book.price) },
          ]}
          actions={(book) => (
            <RowActions
              label={book.title}
              onEdit={() => setEditing(book)}
              onDelete={() => {
                deleteBook.reset();
                setDeleting(book);
              }}
            />
          )}
          empty={
            <EmptyState
              title="No books found"
              description="Add a book or change the filters."
              action={<Button onClick={() => setEditing("new")}>New book</Button>}
            />
          }
        />
      )}

      {editing && (
        <Dialog
          title={editing === "new" ? "New book" : "Edit book"}
          onClose={() => setEditing(null)}
        >
          <BookForm
            initial={editing === "new" ? undefined : editing}
            onSubmit={save}
            onCancel={() => setEditing(null)}
          />
        </Dialog>
      )}
      {deleting && (
        <ConfirmDialog
          title="Delete book"
          message={`${deleting.title} will be deleted. This cannot be undone.`}
          busy={deleteBook.isPending}
          error={deleteBook.isError ? errorMessage(deleteBook.error) : undefined}
          onConfirm={() => confirmDelete(deleting)}
          onCancel={() => setDeleting(null)}
        />
      )}
    </>
  );
}
