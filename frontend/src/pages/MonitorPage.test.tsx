import { act, screen, waitFor, within } from "@testing-library/react";

import { open, serve } from "../test/app";
import { event, runDetail, task } from "../test/samples";
import { FakeStream } from "../test/stream";

test("what happens in a run appears while it happens, and only once", async () => {
  let tasks = [task({ key: "BE-1", status: "running", title: "Books" })];
  serve({
    "GET /runs/run_1/tasks": () => tasks,
    "GET /runs/run_1/events": [event(1, "BE-1 Books started")],
  });
  open("/monitor/run_1");
  const log = await screen.findByRole("region", { name: "Events" });
  expect(await within(log).findByText("BE-1 Books started")).toBeVisible();

  const stream = FakeStream.of("/runs/run_1/stream");
  tasks = [task({ key: "BE-1", status: "unverified", title: "Books" })];
  act(() => {
    stream.send("log", event(1, "BE-1 Books started"));
    stream.send("log", event(2, "BE-1 Books finished, not verified yet"));
  });
  expect(await within(log).findByText("BE-1 Books finished, not verified yet")).toBeVisible();
  expect(within(log).getAllByText("BE-1 Books started")).toHaveLength(1);
  expect(await screen.findByRole("button", { name: /BE-1.*unverified/i })).toBeVisible();
});

test("it shows who is writing now", async () => {
  serve();
  open("/monitor/run_1");
  await screen.findByRole("region", { name: "Progress" });
  act(() =>
    FakeStream.of("/runs/run_1/stream").send("live", {
      id: "run_1",
      state: "developing",
      activity: "running",
      iteration: 0,
      active_seconds: 95,
      progress: {
        agent: "backend_developer",
        purpose: "app/models/books.py",
        chunks: 120,
        seconds: 6,
      },
    }),
  );
  expect(await screen.findByText(/app\/models\/books.py/)).toBeVisible();
  expect(screen.getByText("120 pieces of text in 6 s")).toBeVisible();
});

test("a finished run is not listened to", async () => {
  serve({ "GET /runs/run_1": runDetail({ state: "completed", activity: "finished" }) });
  open("/monitor/run_1");
  const progress = await screen.findByRole("region", { name: "Progress" });
  expect(progress).toHaveTextContent("Completed");
  await waitFor(() => expect(FakeStream.opened.some((s) => s.url.includes("run_1"))).toBe(false));
});
