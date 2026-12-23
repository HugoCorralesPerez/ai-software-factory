import { screen, within } from "@testing-library/react";

import { open, Refusal, serve } from "../test/app";
import { dashboard, event, run } from "../test/samples";

test("a new installation has nothing to show and says what to do", async () => {
  serve();
  open("/");
  expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeVisible();
  const ways = await screen.findAllByRole("link", { name: /demonstration|project/i });
  expect(ways.length).toBeGreaterThan(0);
  expect(screen.queryByRole("list", { name: "Recent runs" })).toBeNull();
});

test("it shows the run in progress, who works and what has happened", async () => {
  const active = run({ state: "testing", project_name: "Tool Library" });
  const finished = run({
    id: "run_0",
    project_name: "Book Club",
    state: "failed",
    activity: "finished",
    resume_state: "testing",
  });
  serve({
    "GET /dashboard": dashboard({
      totals: { ...dashboard().totals, runs: 2, tests_executed: 200, tests_failed: 4 },
      active: [active],
      recent: [finished],
      events: [event(7, "Backend: unit and API tests: 1 of 40 failed", { level: "error" })],
      working_agents: ["qa_engineer"],
    }),
  });
  open("/");
  const stage = await screen.findByRole("region", { name: "Tool Library" });
  expect(within(stage).getAllByText("Testing").length).toBeGreaterThan(0);
  expect(within(stage).getByRole("link", { name: "Follow it" })).toHaveAttribute(
    "href",
    "/monitor/run_1",
  );
  expect(screen.getByRole("link", { name: /Book Club/ })).toHaveTextContent("Failed");
  expect(screen.getByText("98% passed")).toBeVisible();
  expect(screen.getByText("Backend: unit and API tests: 1 of 40 failed")).toBeVisible();
  expect(screen.getByRole("link", { name: /QA Engineer/ })).toHaveTextContent("Working");
});

test("a run that waits for a review is offered for review", async () => {
  const waiting = run({ state: "requirements_ready", activity: "waiting_approval" });
  serve({ "GET /dashboard": dashboard({ active: [waiting] }) });
  open("/");
  expect(await screen.findByRole("link", { name: "Review it" })).toHaveAttribute(
    "href",
    "/runs/run_1",
  );
  expect(screen.getByText("Waiting for your review")).toBeVisible();
});

test("when the platform cannot answer it says so, and it can be asked again", async () => {
  let broken = true;
  const answer = () => (broken ? new Refusal(500, "The database is locked") : dashboard());
  serve({ "GET /dashboard": answer });
  const user = open("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("The database is locked");
  broken = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
});
