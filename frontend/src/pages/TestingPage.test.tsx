import { screen } from "@testing-library/react";

import type { TestCaseOut, TestingOut } from "../api/types";
import { open, serve } from "../test/app";
import { suite, testRun } from "../test/samples";

const nothing: TestingOut = {
  executed: 0,
  passed: 0,
  failed: 0,
  skipped: 0,
  suites: [],
  test_runs: [],
};

const broken: TestCaseOut = {
  id: "case_1",
  suite: "backend",
  name: "test_lists_books_in_order",
  file: "tests/api/test_books.py",
  status: "failed",
  duration_ms: 12,
  message: "assert 1 == 2",
  details: "E  assert 1 == 2",
  criteria: ["AC-1.2"],
};

test("without executions there are no figures to show", async () => {
  serve({ "GET /testing": nothing });
  open("/testing");
  expect(await screen.findByRole("heading", { name: "Testing center" })).toBeVisible();
  expect(await screen.findByText("No tests have run yet")).toBeVisible();
  expect(screen.queryByText(/%/)).toBeNull();
});

test("an execution shows each suite, why a test failed and what was not run", async () => {
  const suites = [
    suite({ status: "failed", passed: 39, failed: 1 }),
    suite({
      name: "e2e",
      title: "Whole application in a browser",
      status: "not_run",
      reason: "The application did not start",
      passed: 0,
      coverage: null,
    }),
  ];
  const { cases, ...summary } = testRun(suites, [broken]);
  serve({
    "GET /testing": {
      ...nothing,
      executed: 40,
      passed: 39,
      failed: 1,
      test_runs: [{ ...summary, project_name: "Corner Library", run_number: 1 }],
    },
    "GET /tests/tst_1": { ...summary, cases },
  });
  const user = open("/testing");
  expect(await screen.findByText("test_lists_books_in_order")).toBeVisible();
  expect(screen.getByText("E assert 1 == 2")).toBeVisible();
  const browser = screen.getByRole("button", { name: /Whole application in a browser/ });
  expect(browser).toHaveTextContent("Not run");
  await user.click(browser);
  expect(screen.getByText("The application did not start")).toBeVisible();
});
