import { screen } from "@testing-library/react";

import { open, Refusal, serve } from "../test/app";
import { application } from "../test/samples";

const failedGate = { key: "criteria", title: "Criteria met", passed: false, detail: "2 of 9" };

test("what is verified and what is not cannot be confused", async () => {
  const partial = application({
    id: "app_2",
    name: "Tool Library",
    status: "partial",
    gates: [...application().gates, failedGate],
  });
  serve({ "GET /applications": [partial, application()] });
  open("/applications");
  const details = await screen.findAllByRole("link", { name: "Details" });
  const [first, second] = details.map((link) => link.closest("li"));
  expect(first).toHaveTextContent(/Tool Library.*Delivered with failures.*1 of 2 conditions met/);
  expect(second).toHaveTextContent(/Library Desk.*Verified.*1 of 1 conditions met/);
});

test("an application can be started and stopped from here", async () => {
  let url: string | null = null;
  serve({
    "GET /applications": () => [application({ preview_url: url })],
    "POST /applications/app_1/preview": () => {
      url = "http://127.0.0.1:5000";
      return { url };
    },
    "DELETE /applications/app_1/preview": () => {
      url = null;
    },
  });
  const user = open("/applications");
  await user.click(await screen.findByRole("button", { name: "Try it" }));
  expect(await screen.findByRole("link", { name: /Open it/ })).toHaveAttribute("href", url);
  await user.click(screen.getByRole("button", { name: "Stop it" }));
  expect(await screen.findByRole("button", { name: "Try it" })).toBeVisible();
});

test("a package that does not start explains itself", async () => {
  serve({
    "GET /applications": [application()],
    "POST /applications/app_1/preview": new Refusal(502, "It did not answer in 60 seconds"),
  });
  const user = open("/applications");
  await user.click(await screen.findByRole("button", { name: "Try it" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("It did not answer in 60 seconds");
});

test("the page of an application shows its conditions, its documents and its fingerprint", async () => {
  serve({
    "GET /applications/app_1": application({
      gates: [...application().gates, failedGate],
      documents: ["README.md", "docs/AUDIT.md", "docs/pictures/books.png"],
    }),
    "GET /runs/run_1/files/content": { path: "README.md", content: "# Desk", truncated: false },
  });
  open("/applications/app_1");
  expect(await screen.findByRole("heading", { name: "Library Desk", level: 1 })).toBeVisible();
  expect(screen.getByText("Criteria met").closest("li")).toHaveTextContent("2 of 9");
  expect(await screen.findByRole("heading", { name: "Desk" })).toBeVisible();
  expect(screen.getByRole("button", { name: "AUDIT.md" })).toBeVisible();
  expect(screen.getByRole("img", { name: "Books page of Library Desk" })).toBeVisible();
  expect(screen.getByText("0".repeat(64))).toBeVisible();
});
