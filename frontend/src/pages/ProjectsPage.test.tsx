import { screen, waitFor, within } from "@testing-library/react";

import { open, Refusal, serve } from "../test/app";
import { project, run } from "../test/samples";

const finished = run({ state: "completed", activity: "finished" });

test("a project is only deleted after a confirmation that says what is lost", async () => {
  let items = [project({ runs: [finished] })];
  const asked = serve({
    "GET /projects": () => items,
    "DELETE /projects/prj_1": () => {
      items = [];
    },
  });
  const user = open("/projects");
  await user.click(await screen.findByRole("button", { name: "Delete Corner Library" }));
  const dialog = screen.getByRole("dialog", { name: "Delete Corner Library" });
  expect(dialog).toHaveTextContent("1 run with all their history");
  expect(asked.some(({ method }) => method === "DELETE")).toBe(false);
  await user.click(within(dialog).getByRole("button", { name: "Delete" }));
  expect(await screen.findByText("There are no projects")).toBeVisible();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a project that is being built can neither be deleted nor built again", async () => {
  serve({ "GET /projects": [project()] });
  open("/projects");
  expect(await screen.findByRole("button", { name: "Delete Corner Library" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Run again" })).toBeDisabled();
});

test("a project that cannot be deleted says why", async () => {
  serve({
    "GET /projects": [project({ runs: [finished] })],
    "DELETE /projects/prj_1": new Refusal(409, "Cancel its runs before deleting a project"),
  });
  const user = open("/projects");
  await user.click(await screen.findByRole("button", { name: "Delete Corner Library" }));
  await user.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent("Cancel its runs before deleting"),
  );
});
