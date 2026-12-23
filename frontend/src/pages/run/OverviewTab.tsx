import { useQuery } from "@tanstack/react-query";
import { Fragment } from "react";
import { Link } from "react-router";

import { events } from "../../api/queries";
import type { RunCounts, RunDetail, TaskStatus } from "../../api/types";
import { EventLine } from "../../components/run/EventLine";
import { Figure, Figures, Loaded, Mark, Panel } from "../../components/ui";
import { count, dateTime, duration, exact, plural, sentence } from "../../lib/format";
import { providerName, TASK_STATUS } from "../../lib/states";

const ORDER: TaskStatus[] = [
  "completed",
  "unverified",
  "running",
  "failed",
  "blocked",
  "cancelled",
  "pending",
];
const FILL: Record<TaskStatus, string> = {
  completed: "bg-ok-mark",
  unverified: "hatched",
  running: "bg-hot-mark",
  failed: "bg-bad-mark",
  blocked: "bg-bad-mark/50",
  cancelled: "bg-faint/50",
  pending: "bg-edge-strong",
};

export function OverviewTab({ run }: { run: RunDetail }) {
  const log = useQuery(events(run.id));
  const { usage, counts } = run;
  const audited = run.phases.some((phase) => phase.state === "auditing" && phase.finished_at);
  return (
    <div className="flex flex-col gap-5">
      <Figures>
        <Figure
          label="Tests"
          value={counts.tests_passed === null ? "Not run" : exact(counts.tests_passed)}
          note={
            counts.tests_passed === null
              ? "They run after the development"
              : counts.tests_failed
                ? `passed, ${exact(counts.tests_failed)} failed`
                : "passed, none failed"
          }
        />
        <Figure
          label="Correction rounds"
          value={exact(run.iteration)}
          note={run.iteration ? "after the first tests" : "none needed until now"}
        />
        <Figure
          label="Open findings"
          value={audited ? exact(counts.open_findings) : "Not audited"}
          note={audited ? "after the audit" : "The audit comes after the tests"}
        />
        <Figure label="Files" value={exact(counts.files)} note="in the project" />
        <Figure
          label="Model answers"
          value={count(usage.model_calls)}
          note={`${duration(Math.round(usage.model_seconds))}, ${count(usage.prompt_tokens + usage.completion_tokens)} tokens`}
        />
        <Figure
          label="Sandboxed executions"
          value={count(usage.sandbox_executions)}
          note={duration(Math.round(usage.sandbox_seconds))}
        />
      </Figures>
      <TaskBar counts={counts} runId={run.id} />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-5">
          <Panel title="Original specification">
            <p className="max-w-[80ch] whitespace-pre-line text-[#cfdbde]">{run.specification}</p>
            <Extra title="Constraints" text={run.constraints} />
            <Extra title="Acceptance criteria" text={run.acceptance_criteria} />
          </Panel>
          <Panel title="How it is built">
            <Conditions run={run} />
          </Panel>
        </div>
        <Panel
          title="Last events"
          actions={
            <Link to={`/runs/${run.id}/logs`} className="link text-sm">
              Whole log
            </Link>
          }
        >
          <Loaded from={log}>
            {(items) => (
              <ol className="-mx-2">
                {items
                  .slice(-12)
                  .toReversed()
                  .map((event) => (
                    <EventLine key={event.seq} event={event} />
                  ))}
              </ol>
            )}
          </Loaded>
        </Panel>
      </div>
    </div>
  );
}

function Extra({ title, text }: { title: string; text: string }) {
  if (!text) return null;
  return (
    <>
      <h3 className="mt-5 mb-1 text-sm text-muted">{title}</h3>
      <p className="max-w-[80ch] whitespace-pre-line text-[#cfdbde]">{text}</p>
    </>
  );
}

/** With what, since when and up to where. It was fixed when the run started. */
function Conditions({ run }: { run: RunDetail }) {
  const { options, grants } = run;
  const { limits } = options;
  const reviews = [
    options.review_requirements && "requirements",
    options.review_architecture && "architecture",
  ].filter(Boolean);
  const rows: [string, string][] = [
    ["Identifier", run.id],
    ["Model", `${run.model}, ${providerName(run.provider)}`],
    ["Technologies", run.technologies.join(", ")],
    ["Created", dateTime(run.created_at)],
    ["Finished", run.finished_at ? dateTime(run.finished_at) : "Not yet"],
    ["Stops for your approval", reviews.length ? sentence(reviews.join(" and ")) : "No"],
    [
      "Limits",
      `${duration(limits.run_minutes * grants * 60)}, ${count(limits.model_calls * grants)} answers, ${count(limits.tokens * grants)} tokens, ${plural(limits.fix_iterations * grants, "correction round")}`,
    ],
  ];
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-2 text-sm">
      {rows.map(([name, value]) => (
        <Fragment key={name}>
          <dt className="text-faint">{name}</dt>
          <dd className="[overflow-wrap:anywhere]">{value}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

/** Tasks by status. Work that nobody has checked is not shown as completed. */
function TaskBar({ counts, runId }: { counts: RunCounts; runId: string }) {
  const parts = ORDER.flatMap((status) => {
    const amount = counts.tasks[status] ?? 0;
    return amount ? [{ status, amount }] : [];
  });
  const total = parts.reduce((sum, part) => sum + part.amount, 0);
  return (
    <Panel
      title="Tasks"
      note={total ? `${counts.tasks.completed ?? 0} of ${total} completed` : undefined}
      actions={
        <Link to={`/runs/${runId}/tasks`} className="link text-sm">
          See them
        </Link>
      }
    >
      {total ? (
        <>
          <div className="flex h-3 gap-0.5" aria-hidden>
            {parts.map(({ status, amount }) => (
              <span
                key={status}
                className={`rounded-[3px] transition-[flex-grow] duration-700 ${FILL[status]}`}
                style={{ flexGrow: amount, flexBasis: 0 }}
              />
            ))}
          </div>
          <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted">
            {parts.map(({ status, amount }) => (
              <li key={status} className="flex items-center gap-2">
                <Mark tone={TASK_STATUS[status].tone} size={12} />
                {amount} {TASK_STATUS[status].label.toLowerCase()}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="text-sm text-muted">The plan has not been made yet.</p>
      )}
    </Panel>
  );
}
