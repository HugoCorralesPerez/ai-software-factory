import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { testing } from "../api/queries";
import type { SuiteTotals, TestingOut, TestRunContext } from "../api/types";
import { Columns } from "../components/charts/Columns";
import { PageHeader } from "../components/shell/PageHeader";
import { TestRunView, triggerName } from "../components/tests/TestRunView";
import { ButtonLink, Empty, Figure, Figures, Loaded, Panel, Status } from "../components/ui";
import { count, dateTime, exact, percent, plural, time } from "../lib/format";
import { PASSED_FAILED } from "./run/TestsTab";

/** More columns than these cannot be told apart. The table has them all. */
const CHARTED = 24;

export function TestingPage() {
  const overview = useQuery(testing());
  return (
    <>
      <PageHeader title="Testing center">
        Every execution of the tests of every generated application, with the results as the tools
        reported them.
      </PageHeader>
      <Loaded from={overview} lines={10}>
        {(data) =>
          data.test_runs.length ? (
            <Overview data={data} />
          ) : (
            <Panel>
              <Empty
                title="No tests have run yet"
                action={<ButtonLink to="/new">New project</ButtonLink>}
              >
                When the development of an application ends, its type checks, unit, API, interface
                and browser tests run in the sandbox and their results appear here.
              </Empty>
            </Panel>
          )
        }
      </Loaded>
    </>
  );
}

function Overview({ data }: { data: TestingOut }) {
  const [chosen, setChosen] = useState(data.test_runs[0]?.id);
  const shown = data.test_runs.find((run) => run.id === chosen) ?? data.test_runs[0];
  const recent = data.test_runs.slice(0, CHARTED).toReversed();
  return (
    <div className="flex flex-col gap-5">
      <Figures>
        <Figure
          label="Executed"
          value={count(data.executed)}
          note={`in ${plural(data.test_runs.length, "execution")}`}
        />
        <Figure
          label="Passed"
          value={count(data.passed)}
          note={data.executed ? percent((100 * data.passed) / data.executed) : undefined}
        />
        <Figure label="Failed" value={count(data.failed)} />
        <Figure
          label="Skipped"
          value={count(data.skipped)}
          note={data.skipped ? "they count as neither" : undefined}
        />
      </Figures>
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Panel title="Executions" note="choose one to see its results">
          <Columns
            label="Tests in each execution"
            height={282}
            series={PASSED_FAILED}
            chosen={shown?.id}
            onChoose={setChosen}
            columns={recent.map((run) => ({
              key: run.id,
              title: `${run.project_name}, run ${run.run_number}. ${triggerName(run.trigger)}, ${dateTime(run.created_at)}`,
              tick: time(run.created_at).slice(0, 5),
              values: [run.passed, run.failed],
            }))}
          />
        </Panel>
        <Panel title="By suite" flush>
          <Suites suites={data.suites} />
        </Panel>
      </div>
      {shown && (
        <Panel
          title={shown.project_name}
          note={`${triggerName(shown.trigger).toLowerCase()}, ${dateTime(shown.created_at)}`}
          actions={
            <ButtonLink look="quiet" to={`/runs/${shown.run_id}/tests`}>
              Open the run
            </ButtonLink>
          }
        >
          <TestRunView key={shown.id} id={shown.id} />
        </Panel>
      )}
      <Panel title="History" note={data.test_runs.length} flush>
        <History runs={data.test_runs} chosen={shown?.id} onChoose={setChosen} />
      </Panel>
    </div>
  );
}

function Suites({ suites }: { suites: SuiteTotals[] }) {
  return (
    <div className="sideways px-2">
      <table className="data-table">
        <thead>
          <tr>
            <th>Suite</th>
            <th className="number">Passed</th>
            <th className="number">Failed</th>
          </tr>
        </thead>
        <tbody>
          {suites.map((suite) => (
            <tr key={suite.name}>
              <td>{suite.title}</td>
              <td className="number">{exact(suite.passed)}</td>
              <td className={`number ${suite.failed ? "text-bad" : "text-faint"}`}>
                {exact(suite.failed)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function History({
  runs,
  chosen,
  onChoose,
}: {
  runs: TestRunContext[];
  chosen: string | undefined;
  onChoose: (id: string) => void;
}) {
  return (
    <div className="max-h-[30rem] overflow-auto px-2">
      <table className="data-table">
        <thead>
          <tr>
            <th>Execution</th>
            <th>Project</th>
            <th>Result</th>
            <th className="number">Passed</th>
            <th className="number">Failed</th>
            <th className="number">Backend coverage</th>
            <th className="number">Frontend coverage</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id} data-chosen={run.id === chosen || undefined}>
              <td className="min-w-44">
                <button
                  type="button"
                  className="link cursor-pointer text-left"
                  aria-pressed={run.id === chosen}
                  onClick={() => onChoose(run.id)}
                >
                  {dateTime(run.created_at)}
                </button>
                <span className="block text-faint">{triggerName(run.trigger)}</span>
              </td>
              <td>
                <Link to={`/runs/${run.run_id}/tests`} className="hover:text-hot">
                  {run.project_name}
                </Link>
                <span className="block text-faint">Run {run.run_number}</span>
              </td>
              <td>
                {run.failed ? (
                  <Status tone="bad" label="Failed" />
                ) : (
                  <Status tone="ok" label="Passed" />
                )}
              </td>
              <td className="number">{exact(run.passed)}</td>
              <td className="number">{exact(run.failed)}</td>
              <td className="number text-muted">{coverage(run.backend_coverage)}</td>
              <td className="number text-muted">{coverage(run.frontend_coverage)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function coverage(value: number | null): string {
  return value === null ? "Not measured" : percent(value);
}
