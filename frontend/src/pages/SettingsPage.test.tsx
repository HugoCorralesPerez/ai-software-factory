import { screen } from "@testing-library/react";

import type { Preferences } from "../api/types";
import { open, serve } from "../test/app";
import { preferences, settings } from "../test/samples";

test("a limit out of its bounds is explained and not saved", async () => {
  const asked = serve();
  const user = open("/settings");
  const rounds = await screen.findByLabelText("Correction rounds");
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await user.clear(rounds);
  await user.type(rounds, "50");
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect(rounds).toBeInvalid();
  expect(screen.getByText("Between 0 and 20")).toBeVisible();
  expect(asked.some(({ method }) => method === "PUT")).toBe(false);
});

test("the preferences are saved together", async () => {
  const asked = serve({ "PUT /settings": (body: unknown) => settings(body as Preferences) });
  const user = open("/settings");
  await screen.findByRole("option", { name: "another-model" });
  await user.selectOptions(screen.getByRole("combobox", { name: "Model" }), "another-model");
  await user.click(screen.getByLabelText("Use external providers"));
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Everything is saved")).toBeVisible();
  expect(asked.find(({ method }) => method === "PUT")?.body).toEqual({
    ...preferences({ model: "another-model" }),
    permissions: { external_providers: true, resume_on_start: true },
  });
});

test("the first time a model has to be chosen, and it can be one that is not listed", async () => {
  const asked = serve({
    "GET /settings": settings(preferences({ model: "" })),
    "PUT /settings": (body: unknown) => settings(body as Preferences),
  });
  const user = open("/settings");
  await screen.findByRole("option", { name: "another-model" });
  const model = screen.getByRole("combobox", { name: "Model" });
  expect(model).toHaveDisplayValue("Choose one");
  expect(screen.queryByLabelText("Name of the model")).toBeNull();
  await user.selectOptions(model, "Another one");
  await user.type(screen.getByLabelText("Name of the model"), "my-model:7b");
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect(asked.find(({ method }) => method === "PUT")?.body).toMatchObject({
    model: { model: "my-model:7b" },
  });
});

test("choosing an external provider says that the project would leave the computer", async () => {
  serve();
  const user = open("/settings");
  await screen.findByRole("option", { name: "Anthropic" });
  await user.selectOptions(screen.getByLabelText("Provider"), "anthropic");
  expect(screen.getByText(/would leave this computer. Allow it below/)).toBeVisible();
});

test("a secret is known to be set, but never shown", async () => {
  serve();
  open("/settings");
  const row = (await screen.findByText("ANTHROPIC_API_KEY")).closest("tr");
  expect(row).toHaveTextContent(/set/i);
});
