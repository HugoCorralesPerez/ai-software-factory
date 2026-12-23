import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";

import { events, executions, modelCalls } from "../../api/queries";
import type { RunDetail } from "../../api/types";
import { EventLog } from "../../components/run/EventLog";
import { Executions } from "../../components/run/Executions";
import { ModelCalls } from "../../components/run/ModelCalls";
import { Loaded, Panel } from "../../components/ui";
import { count } from "../../lib/format";

const LOGS = [
  { key: "events", label: "Events" },
  { key: "questions", label: "Questions to the model" },
  { key: "executions", label: "Executions in the sandbox" },
];

export function LogsTab({ run }: { run: RunDetail }) {
  const [params, setParams] = useSearchParams();
  const chosen = LOGS.find((log) => log.key === params.get("log")) ?? LOGS[0];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2">
        {LOGS.map((log) => (
          <button
            key={log.key}
            type="button"
            className="chip"
            aria-pressed={log === chosen}
            onClick={() => setParams({ log: log.key }, { replace: true })}
          >
            {log.label}
          </button>
        ))}
      </div>
      {chosen?.key === "questions" ? (
        <Questions runId={run.id} />
      ) : chosen?.key === "executions" ? (
        <Programs runId={run.id} />
      ) : (
        <Events runId={run.id} />
      )}
    </div>
  );
}

function Events({ runId }: { runId: string }) {
  const log = useQuery(events(runId));
  return (
    <Panel title="Events" note={log.data && count(log.data.length)}>
      <Loaded from={log} lines={10}>
        {(items) => <EventLog events={items} tall />}
      </Loaded>
    </Panel>
  );
}

function Questions({ runId }: { runId: string }) {
  const calls = useQuery(modelCalls(runId));
  return (
    <Panel title="Questions to the model" note={calls.data && count(calls.data.length)}>
      <Loaded from={calls} lines={10}>
        {(items) => <ModelCalls calls={items} />}
      </Loaded>
    </Panel>
  );
}

function Programs({ runId }: { runId: string }) {
  const list = useQuery(executions(runId));
  return (
    <Panel title="Executions in the sandbox" note={list.data && count(list.data.length)}>
      <Loaded from={list} lines={10}>
        {(items) => <Executions executions={items} />}
      </Loaded>
    </Panel>
  );
}
