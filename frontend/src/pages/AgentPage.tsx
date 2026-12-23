import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { agent as agentQuery } from "../api/queries";
import type { AgentDetail, AgentTask } from "../api/types";
import { AgentIcon } from "../components/agents/AgentIcon";
import { Document } from "../components/documents/Document";
import { ModelCalls } from "../components/run/ModelCalls";
import { PageHeader } from "../components/shell/PageHeader";
import { Empty, Failure, Figure, Figures, Loading, Panel, Status } from "../components/ui";
import { ago, count, dateTime, exact, plural, roughly } from "../lib/format";
import { TASK_STATUS } from "../lib/states";
import { KINDS } from "./AgentsPage";

export function AgentPage() {
  const { role = "" } = useParams();
  const detail = useQuery(agentQuery(role));
  if (detail.isError) return <Failure error={detail.error} onRetry={() => void detail.refetch()} />;
  if (!detail.data) return <Loading lines={12} />;
  return <Agent agent={detail.data} />;
}

function Agent({ agent }: { agent: AgentDetail }) {
  const { stats } = agent;
  const working = agent.state === "working";
  const answered = agent.kind !== "deterministic";
  return (
    <>
      <PageHeader
        title={agent.name}
        above={
          <Link to="/agents" className="link">
            Agents
          </Link>
        }
        actions={<AgentIcon agent={agent.role} working={working} size="lg" />}
      >
        {agent.mission}
      </PageHeader>
      <div className="flex flex-col gap-5">
        <Figures>
          <Figure
            label="Now"
            value={
              <span className={working ? "text-hot" : ""}>{working ? "Working" : "Idle"}</span>
            }
            note={
              agent.current ? `${agent.current.title}, ${agent.current.project_name}` : undefined
            }
          />
          <Figure
            label="Completed tasks"
            value={exact(stats.tasks_completed)}
            note={`${exact(stats.tasks_failed)} failed`}
          />
          <Figure label="Documents" value={exact(stats.documents)} note="with all their versions" />
          {answered && (
            <>
              <Figure
                label="Answers of the model"
                value={count(stats.model_calls)}
                note={`${count(stats.rejected_answers)} rejected by the checks`}
              />
              <Figure
                label="Time of the model"
                value={roughly(stats.model_seconds)}
                note={plural(stats.tokens, "token")}
              />
            </>
          )}
        </Figures>
        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)]">
          <Panel title="What it may do" note={KINDS[agent.kind].label}>
            <p className="mb-5 text-sm text-muted">{KINDS[agent.kind].explanation}.</p>
            <dl className="flex flex-col gap-5 text-sm">
              <Listed title="Receives" items={agent.inputs} />
              <Listed title="Delivers" items={agent.outputs} />
              <Listed title="Tools" items={agent.tools} />
              <Listed title="Its work is accepted when" items={agent.success_criteria} />
              <Listed
                title="Files it may write"
                items={agent.write_scopes}
                none="None. It reads, but it changes nothing."
                code
              />
            </dl>
          </Panel>
          <div className="flex min-w-0 flex-col gap-5">
            <Panel title="Assigned tasks" note={agent.history.length || undefined} flush>
              <History tasks={agent.history} />
            </Panel>
            {answered && (
              <Panel title="Last questions to the model" flush>
                <div className="px-3">
                  <ModelCalls calls={agent.calls} own />
                </div>
              </Panel>
            )}
          </div>
        </div>
        {agent.instructions && (
          <Panel title="Instructions" note="exactly as the model receives them">
            <Document text={agent.instructions} />
          </Panel>
        )}
      </div>
    </>
  );
}

function Listed({
  title,
  items,
  none = "Nothing",
  code = false,
}: {
  title: string;
  items: string[];
  none?: string;
  code?: boolean;
}) {
  return (
    <div>
      <dt className="mb-1 text-faint">{title}</dt>
      {items.length ? (
        items.map((item) => (
          <dd key={item} className={code ? "font-mono text-xs leading-6" : "leading-6"}>
            {item}
          </dd>
        ))
      ) : (
        <dd className="text-muted">{none}</dd>
      )}
    </div>
  );
}

function History({ tasks }: { tasks: AgentTask[] }) {
  if (!tasks.length)
    return (
      <div className="px-5">
        <Empty title="It has not worked on any task yet" />
      </div>
    );
  return (
    <div className="max-h-[30rem] overflow-auto px-2">
      <table className="data-table">
        <thead>
          <tr>
            <th>Task</th>
            <th>Project</th>
            <th>Status</th>
            <th>When</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((task) => (
            <tr key={`${task.run_id}${task.key}`}>
              <td className="min-w-52">
                <Link to={`/runs/${task.run_id}/tasks?task=${task.key}`} className="link">
                  {task.title}
                </Link>
                <span className="line-clamp-1 text-faint">{task.error ?? task.summary}</span>
              </td>
              <td className="text-muted">{task.project_name}</td>
              <td>
                <Status {...TASK_STATUS[task.status]} />
              </td>
              <td className="whitespace-nowrap text-muted">
                {task.started_at && (
                  <time dateTime={task.started_at} title={dateTime(task.started_at)}>
                    {ago(task.started_at)}
                  </time>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
