import { screen, within } from "@testing-library/react";

import { open, Refusal, serve } from "../../test/app";
import { run, runDetail, task } from "../../test/samples";

const waiting = runDetail({
  state: "requirements_ready",
  activity: "waiting_approval",
  pending_approval: "requirements",
});

test("a review can be approved", async () => {
  let detail = waiting;
  const asked = serve({
    "GET /runs/run_1": () => detail,
    "POST /runs/run_1/decision": () => {
      detail = runDetail({ state: "designing" });
    },
  });
  const user = open("/runs/run_1");
  const review = await screen.findByRole("region", { name: "Review" });
  await user.click(within(review).getByRole("button", { name: "Approve" }));
  expect((await screen.findAllByText("Designing")).length).toBeGreaterThan(0);
  expect(screen.queryByRole("region", { name: "Review" })).toBeNull();
  expect(asked).toContainEqual({
    method: "POST",
    path: "/runs/run_1/decision",
    body: { approved: true, comment: "" },
  });
});

test("asking for changes needs to say which ones", async () => {
  const asked = serve({
    "GET /runs/run_1": waiting,
    "POST /runs/run_1/decision": undefined,
  });
  const user = open("/runs/run_1");
  const change = await screen.findByRole("button", { name: "Ask for changes" });
  expect(change).toBeDisabled();
  await user.type(screen.getByLabelText("Comments"), "Books need an ISBN");
  await user.click(change);
  expect(asked.find(({ method }) => method === "POST")?.body).toEqual({
    approved: false,
    comment: "Books need an ISBN",
  });
});

test("cancelling asks first and says what is kept", async () => {
  const asked = serve({ "POST /runs/run_1/cancel": undefined });
  const user = open("/runs/run_1");
  await user.click(await screen.findByRole("button", { name: "Cancel" }));
  const dialog = screen.getByRole("dialog", { name: "Cancel Corner Library" });
  expect(dialog).toHaveTextContent("Everything done until now is kept");
  await user.click(within(dialog).getByRole("button", { name: "Go back" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  await user.click(screen.getByRole("button", { name: "Cancel the run" }));
  expect(asked.filter(({ method }) => method === "POST")).toHaveLength(1);
});

test("a run that failed says why and can continue, and the reason not to is shown", async () => {
  serve({
    "GET /runs/run_1": runDetail({
      state: "failed",
      activity: "finished",
      resume_state: "testing",
      error: "2 tests still fail after 3 rounds",
    }),
    "POST /runs/run_1/resume": new Refusal(409, "Ollama is not running"),
  });
  const user = open("/runs/run_1");
  expect(await screen.findByText("2 tests still fail after 3 rounds")).toBeVisible();
  expect(screen.queryByRole("link", { name: "Open the application" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Resume" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Ollama is not running");
});

test("what no test has confirmed is never presented as completed", async () => {
  serve({
    "GET /runs/run_1/tasks": [
      task({ key: "FND-1", status: "completed" }),
      task({ key: "BE-1", status: "unverified", depends_on: ["FND-1"] }),
      task({ key: "BE-2", status: "failed", error: "The answer was not valid Python" }),
      task({ key: "QA-1", status: "blocked", depends_on: ["BE-1", "BE-2"] }),
    ],
  });
  const user = open("/runs/run_1/tasks");
  const table = await screen.findByRole("table");
  const row = (key: string) => {
    const found = within(table).getByText(key).closest("tr");
    if (!found) throw new Error(`There is no row for ${key}`);
    return found;
  };
  expect(row("FND-1")).toHaveTextContent("Completed");
  expect(row("BE-1")).toHaveTextContent("Unverified");
  expect(row("BE-2")).toHaveTextContent("FailedThe answer was not valid Python");
  expect(row("QA-1")).toHaveTextContent("Blocked");

  await user.click(within(row("BE-1")).getByRole("button", { name: "Task BE-1" }));
  expect(screen.getByRole("dialog", { name: "BE-1 Task BE-1" })).toHaveTextContent(
    "no test has confirmed it yet",
  );
});

test("another run of the same project opens when it starts", async () => {
  serve({
    "GET /runs/run_1": runDetail({ state: "completed", activity: "finished" }),
    "POST /projects/prj_1/runs": run({ id: "run_2" }),
    "GET /runs/run_2": runDetail({ id: "run_2", number: 2 }),
  });
  const user = open("/runs/run_1");
  await user.click(await screen.findByRole("button", { name: "Run again" }));
  expect(await screen.findByRole("heading", { name: "Execution monitor" })).toBeVisible();
});

test("an address that does not exist says so", async () => {
  serve({ "GET /runs/run_9": new Refusal(404, "Run run_9 does not exist") });
  open("/runs/run_9");
  expect(await screen.findByRole("alert")).toHaveTextContent("Run run_9 does not exist");
});
