import { screen } from "@testing-library/react";

import { open, Refusal, serve } from "../test/app";
import { project, run, runDetail } from "../test/samples";

const TEXT = "Build a web application to lend tools between neighbours.";

test("a project without name or description is not sent", async () => {
  const asked = serve();
  const user = open("/new");
  await user.click(await screen.findByRole("button", { name: "Build it" }));
  expect(screen.getByLabelText("Name")).toBeInvalid();
  expect(screen.getByText("Give the project a name")).toBeVisible();
  expect(screen.getByLabelText("What it has to do")).toBeInvalid();
  expect(asked.filter(({ method }) => method === "POST")).toEqual([]);

  await user.type(screen.getByLabelText("Name"), "Tools");
  expect(screen.getByLabelText("Name")).toBeValid();
});

test("a specification becomes a project and a run that can be followed", async () => {
  const asked = serve({
    "POST /projects": project({ id: "prj_1" }),
    "POST /projects/prj_1/runs": run(),
    "GET /runs/run_1": runDetail({ project_name: "Tools" }),
  });
  const user = open("/new");
  await user.type(await screen.findByLabelText("Name"), "Tools");
  await user.type(screen.getByLabelText("What it has to do"), TEXT);
  await user.type(screen.getByLabelText("Constraints (optional)"), "No accounts");
  await user.click(screen.getByLabelText("Stop to review the requirements"));
  await user.selectOptions(await screen.findByLabelText("Model"), "another-model");
  await user.click(screen.getByRole("button", { name: "Build it" }));

  expect(await screen.findByRole("heading", { name: "Execution monitor" })).toBeVisible();
  const sent = asked.filter(({ method }) => method === "POST");
  expect(sent[0]?.body).toMatchObject({
    name: "Tools",
    specification: TEXT,
    constraints: "No accounts",
    is_demo: false,
  });
  expect(sent[1]?.body).toEqual({ model: "another-model", review_requirements: true });
});

test("when the run cannot start, it says why and leaves nothing behind", async () => {
  const asked = serve({
    "POST /projects": project({ id: "prj_1" }),
    "POST /projects/prj_1/runs": new Refusal(409, "Ollama is not running"),
    "DELETE /projects/prj_1": undefined,
  });
  const user = open("/new");
  await user.type(await screen.findByLabelText("Name"), "Tools");
  await user.type(screen.getByLabelText("What it has to do"), TEXT);
  await user.click(screen.getByRole("button", { name: "Build it" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Ollama is not running");
  expect(asked).toContainEqual({ method: "DELETE", path: "/projects/prj_1", body: undefined });
  expect(screen.getByLabelText("What it has to do")).toHaveValue(TEXT);
});

test("the demonstration is marked as such only while nobody changes its text", async () => {
  const asked = serve({ "POST /projects": new Refusal(409, "Not now") });
  const user = open("/new?demo");
  const text = await screen.findByLabelText("What it has to do");
  expect(text).toHaveValue("Build a personal finance management web application.");
  await user.click(screen.getByRole("button", { name: "Build it" }));
  await screen.findByRole("alert");
  await user.type(text, " With accounts.");
  await user.click(screen.getByRole("button", { name: "Build it" }));
  const created = asked.filter(({ path, method }) => method === "POST" && path === "/projects");
  expect(created.map(({ body }) => (body as { is_demo: boolean }).is_demo)).toEqual([true, false]);
});

test("without a model it says where to choose one", async () => {
  serve({
    "GET /settings": { preferences: { model: { provider: "ollama", model: "" } }, environment: [] },
  });
  open("/new");
  expect(await screen.findByText(/No model has been chosen yet/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Choose a model" })).toHaveAttribute("href", "/settings");
});
