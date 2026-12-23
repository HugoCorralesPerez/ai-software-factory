import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { testRuns } from "../../api/queries";
import type { RunDetail, TestRunOut } from "../../api/types";
import { Columns } from "../../components/charts/Columns";
import { TestRunView, triggerName } from "../../components/tests/TestRunView";
import { Empty, Figure, Figures, Loaded, Panel } from "../../components/ui";
import { dateTime, exact, percent } from "../../lib/format";

export const PASSED_FAILED = [
  { label: "Passed", fill: "var(--color-ok-mark)" },
  { label: "Failed", fill: "var(--color-bad-mark)" },
];

export function TestsTab({ run }: { run: RunDetail }) {
  const list = useQuery(testRuns(run.id));
  return (
    <Loaded from={list} lines={8}>
      {(items) => {
        const last = items.at(-1);
        if (!last)
          return (
            <Panel>
              <Empty title="No tests have run yet">
                Every suite runs when the development ends. Until then, the work of the agents
                appears as unverified.
              </Empty>
            </Panel>
          );
        return <History key={last.id} items={items} last={last} />;
      }}
    </Loaded>
  );
}

function History({ items, last }: { items: TestRunOut[]; last: TestRunOut }) {
  const [chosen, setChosen] = useState(last.id);
  const shown = items.find((item) => item.id === chosen) ?? last;
  return (
    <div className="flex flex-col gap-5">
      <Figures>
        <Figure
          label="Passed"
          value={exact(shown.passed)}
          note={shown.skipped ? `${shown.skipped} skipped` : undefined}
        />
        <Figure label="Failed" value={exact(shown.failed)} />
        <Figure label="Backend coverage" {...coverage(shown.backend_coverage)} />
        <Figure label="Frontend coverage" {...coverage(shown.frontend_coverage)} />
      </Figures>
      {items.length > 1 && (
        <Panel title="Executions" note="the whole set of suites, each time">
          <Columns
            label="Tests in each execution"
            series={PASSED_FAILED}
            chosen={shown.id}
            onChoose={setChosen}
            columns={items.map((item) => ({
              key: item.id,
              title: `${triggerName(item.trigger)}, ${dateTime(item.created_at)}`,
              tick: item.iteration ? `Round ${item.iteration}` : "First",
              values: [item.passed, item.failed],
            }))}
          />
        </Panel>
      )}
      <Panel title={triggerName(shown.trigger)} note={dateTime(shown.created_at)}>
        <TestRunView key={shown.id} id={shown.id} />
      </Panel>
    </div>
  );
}

function coverage(value: number | null) {
  return value === null
    ? { value: "Not measured" }
    : { value: percent(value), note: "of the lines" };
}
