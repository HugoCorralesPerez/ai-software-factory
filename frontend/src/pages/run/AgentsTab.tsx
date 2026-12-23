import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { modelCalls, tasks } from "../../api/queries";
import type { AgentRole, ModelCallOut, RunDetail, TaskOut } from "../../api/types";
import { AgentIcon } from "../../components/agents/AgentIcon";
import { Bars } from "../../components/charts/Bars";
import { ModelCalls } from "../../components/run/ModelCalls";
import { Loaded, Mark, Panel } from "../../components/ui";
import { AGENT_NAMES } from "../../lib/agents";
import { count, duration, plural } from "../../lib/format";
import { TASK_STATUS } from "../../lib/states";

/** Who took part in the run, and with what result. */
export function AgentsTab({ run }: { run: RunDetail }) {
  const work = useQuery(tasks(run.id));
  const calls = useQuery(modelCalls(run.id));
  return (
    <Loaded from={work} lines={8}>
      {(items) => (
        <Loaded from={calls} lines={8}>
          {(questions) => (
            <div className="flex flex-col gap-5">
              <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
                <Panel title="Who did what">
                  <ul className="flex flex-col divide-y divide-edge">
                    {(Object.keys(AGENT_NAMES) as AgentRole[]).map((role) => (
                      <Member
                        key={role}
                        role={role}
                        tasks={items.filter((task) => task.agent === role)}
                        calls={questions.filter((call) => call.agent === role)}
                        runId={run.id}
                      />
                    ))}
                  </ul>
                </Panel>
                <ModelTime calls={questions} />
              </div>
              <Panel title="Questions to the model" note={count(questions.length)} flush>
                <div className="px-3">
                  <ModelCalls calls={questions.toReversed()} />
                </div>
              </Panel>
            </div>
          )}
        </Loaded>
      )}
    </Loaded>
  );
}

function Member({
  role,
  tasks: work,
  calls,
  runId,
}: {
  role: AgentRole;
  tasks: TaskOut[];
  calls: ModelCallOut[];
  runId: string;
}) {
  const working = work.some((task) => task.status === "running");
  const rejected = calls.filter((call) => call.status === "rejected").length;
  const idle = !work.length && !calls.length;
  return (
    <li className={`flex items-start gap-3.5 py-3.5 ${idle ? "opacity-55" : ""}`}>
      <AgentIcon agent={role} working={working} />
      <div className="min-w-0 flex-1 text-sm">
        <p>
          <Link to={`/agents/${role}`} className="font-[560] hover:text-hot">
            {AGENT_NAMES[role]}
          </Link>
        </p>
        <p className="text-faint">
          {calls.length
            ? `${plural(calls.length, "answer")} from the model${rejected ? `, ${rejected} rejected` : ""}`
            : idle
              ? "Has not taken part"
              : "Worked without a model"}
        </p>
        {work.length > 0 && (
          <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5">
            {work.map((task) => (
              <li key={task.id}>
                <Link
                  to={`/runs/${runId}/tasks?task=${task.key}`}
                  className="flex items-center gap-1.5 text-muted hover:text-text"
                >
                  <Mark tone={TASK_STATUS[task.status].tone} size={12} />
                  {task.title}
                  <span className="sr-only">, {TASK_STATUS[task.status].label}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}

function ModelTime({ calls }: { calls: ModelCallOut[] }) {
  const totals = new Map<string, { seconds: number; tokens: number }>();
  for (const call of calls) {
    const known = totals.get(call.agent) ?? { seconds: 0, tokens: 0 };
    totals.set(call.agent, {
      seconds: known.seconds + call.duration_ms / 1000,
      tokens: known.tokens + call.completion_tokens,
    });
  }
  const bars = [...totals]
    .toSorted(([, a], [, b]) => b.seconds - a.seconds)
    .map(([role, total]) => ({
      key: role,
      label: AGENT_NAMES[role as AgentRole] ?? role,
      value: total.seconds,
      text: duration(total.seconds),
      note: `${count(total.tokens)} tokens written`,
    }));
  return (
    <Panel title="Time of the model">
      {bars.length ? (
        <Bars label="Time of the model for each agent" bars={bars} />
      ) : (
        <p className="text-sm text-muted">No model has been asked yet.</p>
      )}
    </Panel>
  );
}
