import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useState } from "react";

import { testRun } from "../../api/queries";
import type { SuiteOut, TestCaseOut } from "../../api/types";
import { duration, percent, plural } from "../../lib/format";
import type { Tone } from "../../lib/states";
import { Empty, Loaded, Mark, Scroller, Status } from "../ui";

const SUITE_STATUS: Record<SuiteOut["status"], { label: string; tone: Tone }> = {
  passed: { label: "Passed", tone: "ok" },
  failed: { label: "Failed", tone: "bad" },
  error: { label: "Did not finish", tone: "bad" },
  not_run: { label: "Not run", tone: "doubt" },
};
const CASE_TONE: Record<TestCaseOut["status"], Tone> = {
  passed: "ok",
  failed: "bad",
  skipped: "idle",
};
const TRIGGERS: Record<string, string> = {
  first: "First execution",
  regression: "Everything again after a correction",
  resumed: "Everything again when the run was resumed",
};

export function triggerName(trigger: string): string {
  return TRIGGERS[trigger] ?? trigger;
}

/** One execution of the suites, with each test and why it failed. */
export function TestRunView({ id }: { id: string }) {
  const detail = useQuery(testRun(id));
  return (
    <Loaded from={detail} lines={8}>
      {(run) => (
        <ul className="flex flex-col divide-y divide-edge">
          {run.suites.map((suite) => (
            <Suite
              key={suite.name}
              suite={suite}
              cases={run.cases.filter((item) => item.suite === suite.name)}
            />
          ))}
        </ul>
      )}
    </Loaded>
  );
}

function Suite({ suite, cases }: { suite: SuiteOut; cases: TestCaseOut[] }) {
  const [open, setOpen] = useState(suite.status === "failed" || suite.status === "error");
  const total = suite.passed + suite.failed + suite.skipped;
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="grid w-full cursor-pointer grid-cols-[1rem_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 rounded-lg px-1 py-3 text-left hover:bg-edge/40 sm:grid-cols-[1rem_minmax(0,1fr)_9rem_8.5rem]"
      >
        <ChevronRight
          aria-hidden
          className={`size-4 text-faint transition-transform ${open ? "rotate-90" : ""}`}
        />
        <span className="min-w-0">
          <span className="block truncate font-[540]">{suite.title}</span>
          <span className="block text-sm text-faint">
            {duration(suite.duration_ms / 1000)}
            {suite.coverage !== null && `, ${percent(suite.coverage)} of the lines covered`}
          </span>
        </span>
        <span className="tabular hidden text-sm text-muted sm:block">
          {suite.failed > 0 ? `${suite.failed} of ${total} failed` : `${suite.passed} passed`}
          {suite.skipped > 0 && `, ${suite.skipped} skipped`}
        </span>
        <Status {...SUITE_STATUS[suite.status]} />
      </button>
      {open && (
        <div className="pb-4 pl-8">
          {suite.reason && <p className="mb-2 text-sm text-doubt">{suite.reason}</p>}
          {cases.length ? (
            <Cases cases={cases} />
          ) : (
            <Empty title="This suite has no results">
              {suite.status === "not_run" ? "It was not executed." : ""}
            </Empty>
          )}
        </div>
      )}
    </li>
  );
}

const PAGE = 40;

function Cases({ cases }: { cases: TestCaseOut[] }) {
  const [all, setAll] = useState(false);
  const order = { failed: 0, skipped: 1, passed: 2 };
  const sorted = cases.toSorted((a, b) => order[a.status] - order[b.status]);
  const shown = all ? sorted : sorted.slice(0, PAGE);
  return (
    <>
      <ul className="flex flex-col gap-1.5 text-sm">
        {shown.map((item) => (
          <li key={item.id} className="flex gap-2.5">
            <span className="mt-1">
              <Mark tone={CASE_TONE[item.status]} size={12} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-baseline gap-x-3">
                <span className="[overflow-wrap:anywhere]">{item.name}</span>
                <span className="sr-only">{item.status}</span>
                {item.criteria.length > 0 && (
                  <span className="font-mono text-xs text-faint">{item.criteria.join(", ")}</span>
                )}
                {item.duration_ms > 0 && (
                  <span className="tabular ml-auto text-xs text-faint">
                    {duration(item.duration_ms / 1000)}
                  </span>
                )}
              </p>
              {item.status === "failed" && (
                <div className="mt-1.5 mb-2">
                  <p className="font-mono text-xs text-faint [overflow-wrap:anywhere]">
                    {item.file}
                  </p>
                  <Scroller
                    label={`Why ${item.name} failed`}
                    className="mt-1.5 max-h-72 rounded-xl border border-bad-mark/35 bg-floor/60 px-4 py-3"
                  >
                    <pre className="code whitespace-pre-wrap [overflow-wrap:anywhere]">
                      {item.details || item.message}
                    </pre>
                  </Scroller>
                </div>
              )}
              {item.status === "skipped" && item.message && (
                <p className="text-faint">{item.message}</p>
              )}
            </div>
          </li>
        ))}
      </ul>
      {!all && cases.length > PAGE && (
        <button
          type="button"
          className="link mt-3 cursor-pointer text-sm"
          onClick={() => setAll(true)}
        >
          Show {plural(cases.length - PAGE, "more test")}
        </button>
      )}
    </>
  );
}
