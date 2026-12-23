import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { artifact, artifacts } from "../../api/queries";
import type { RequirementsSpec, RunDetail, TaskOut } from "../../api/types";
import { Dialog, Status } from "../../components/ui";
import { agentName } from "../../lib/agents";
import { dataOf } from "../../lib/artifacts";
import { PRIORITY, TASK_STATUS } from "../../lib/states";

/** What a task had to do and what came out of it. */
export function TaskDialog({
  run,
  task,
  onClose,
}: {
  run: RunDetail;
  task: TaskOut;
  onClose: () => void;
}) {
  const sentences = useCriterionSentences(run.id);
  return (
    <Dialog title={`${task.key} ${task.title}`} onClose={onClose}>
      <div className="flex flex-col gap-4 text-sm">
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-muted">
          <Status {...TASK_STATUS[task.status]} />
          <span>{agentName(task.agent)}</span>
          <span>{PRIORITY[task.priority] ?? task.priority}</span>
          {task.attempts > 1 && <span>{task.attempts} attempts</span>}
        </p>
        <p className="whitespace-pre-line">{task.description}</p>
        {task.status === "unverified" && (
          <p className="rounded-xl border border-doubt-mark/45 bg-doubt-mark/10 px-4 py-3">
            The work compiles and respects its contract, but no test has confirmed it yet.
          </p>
        )}
        {task.summary && <Part title="Result">{task.summary}</Part>}
        {task.error && (
          <Part title="Problem">
            <span className="whitespace-pre-line text-bad [overflow-wrap:anywhere]">
              {task.error}
            </span>
          </Part>
        )}
        {task.files.length > 0 && (
          <Part title="Files">
            <ul className="flex flex-col gap-1">
              {task.files.map((path) => (
                <li key={path}>
                  <Link
                    to={`/runs/${run.id}/files?path=${encodeURIComponent(path)}`}
                    className="link font-mono text-xs [overflow-wrap:anywhere]"
                  >
                    {path}
                  </Link>
                </li>
              ))}
            </ul>
          </Part>
        )}
        {task.criteria.length > 0 && (
          <Part title="Criteria it has to meet">
            <ul className="flex flex-col gap-2">
              {task.criteria.map((id) => (
                <li key={id}>
                  <span className="font-mono text-xs text-faint">{id}</span> {sentences.get(id)}
                </li>
              ))}
            </ul>
          </Part>
        )}
        {task.depends_on.length > 0 && (
          <Part title="Waits for">
            <span className="font-mono text-xs">{task.depends_on.join(", ")}</span>
          </Part>
        )}
      </div>
    </Dialog>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title}>
      <h3 className="mb-1 text-sm font-normal text-faint">{title}</h3>
      {children}
    </section>
  );
}

function useCriterionSentences(runId: string): Map<string, string> {
  const list = useQuery(artifacts(runId));
  const written = list.data?.some((item) => item.kind === "requirements") ?? false;
  const requirements = useQuery({ ...artifact(runId, "requirements"), enabled: written });
  const spec = requirements.data && dataOf<RequirementsSpec>(requirements.data);
  return new Map(
    spec?.acceptance_criteria.map((item) => [
      item.id,
      `Given ${item.given}, when ${item.when}, then ${item.then}`,
    ]),
  );
}
