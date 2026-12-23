import { useQuery } from "@tanstack/react-query";
import { FolderOpen, Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";

import { useLiveRun } from "../api/live";
import { events, executions, modelCalls, run as runQuery, runs, tasks } from "../api/queries";
import type { RunDetail, RunSummary } from "../api/types";
import { AnswerStrip } from "../components/charts/AnswerStrip";
import { TaskGraph } from "../components/graph/TaskGraph";
import { BigLine } from "../components/line/RunLine";
import { RunControl } from "../components/run/actions";
import { ApprovalPanel } from "../components/run/ApprovalPanel";
import { EventLog } from "../components/run/EventLog";
import { Executions } from "../components/run/Executions";
import { ModelCallDialog } from "../components/run/ModelCalls";
import { Now } from "../components/run/Now";
import { PageHeader } from "../components/shell/PageHeader";
import { ButtonLink, Empty, Failure, Loaded, Loading, Panel, Status } from "../components/ui";
import { count, duration, plural } from "../lib/format";
import { describeRun, isFinished, isMoving } from "../lib/states";
import { useWorked } from "../lib/useNow";
import { TaskDialog } from "./run/TaskDialog";

/** What a run is doing. Without an address, the one that moves now or the last one. */
export function MonitorPage() {
  const { runId } = useParams();
  const list = useQuery(runs());
  const chosen = runId ?? (list.data?.find(isMoving) ?? list.data?.[0])?.id;
  if (chosen) return <Monitor key={chosen} runId={chosen} all={list.data ?? []} />;
  return (
    <>
      <PageHeader title="Execution monitor" />
      <Loaded from={list}>
        {() => (
          <Panel>
            <Empty
              title="There is nothing to follow yet"
              action={
                <ButtonLink to="/new" look="primary" icon={Plus}>
                  New project
                </ButtonLink>
              }
            >
              When a run starts, its phases, tasks, questions to the model and tests appear here
              while they happen.
            </Empty>
          </Panel>
        )}
      </Loaded>
    </>
  );
}

function Monitor({ runId, all }: { runId: string; all: RunSummary[] }) {
  const detail = useQuery(runQuery(runId));
  const live = useLiveRun(runId, detail.data ? isMoving(detail.data) : false);
  if (detail.isError) return <Failure error={detail.error} onRetry={() => void detail.refetch()} />;
  const run = detail.data && (live ? { ...detail.data, ...live } : detail.data);
  return (
    <>
      <PageHeader
        title="Execution monitor"
        actions={
          <>
            {all.length > 1 && <RunChoice runs={all} chosen={runId} />}
            {run && <RunControl run={run} />}
            <ButtonLink to={`/runs/${runId}`} icon={FolderOpen}>
              Workspace
            </ButtonLink>
          </>
        }
      />
      {run ? (
        <div className="flex flex-col gap-5">
          <section aria-label="Progress" className="glass animate-rise px-5 pt-5 pb-4 sm:px-7">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <h2 className="text-xl">{run.project_name}</h2>
              <Status {...describeRun(run)} />
            </div>
            <div className="mt-3">
              <BigLine run={run} phases={run.phases} />
            </div>
            {(run.activity === "running" || run.activity === "queued") && (
              <div className="mt-2 border-t border-edge pt-4">
                <Now run={run} live={live} />
              </div>
            )}
            {run.error && isFinished(run) && (
              <p className="mt-2 border-t border-edge pt-3 text-sm text-bad">{run.error}</p>
            )}
          </section>
          {run.pending_approval && <ApprovalPanel run={run} subject={run.pending_approval} />}
          <Budget run={run} />
          <Dependencies run={run} />
          <div className="grid items-start gap-5 xl:grid-cols-2">
            <Happenings runId={run.id} />
            <div className="flex min-w-0 flex-col gap-5">
              <Answers runId={run.id} />
              <Programs runId={run.id} />
            </div>
          </div>
        </div>
      ) : (
        <Loading lines={10} />
      )}
    </>
  );
}

function RunChoice({ runs: all, chosen }: { runs: RunSummary[]; chosen: string }) {
  const navigate = useNavigate();
  return (
    <select
      aria-label="Run"
      className="field !w-auto max-w-64"
      value={chosen}
      onChange={(event) => void navigate(`/monitor/${event.target.value}`)}
    >
      {all.map((run) => (
        <option key={run.id} value={run.id}>
          {run.project_name}, run {run.number}
        </option>
      ))}
    </select>
  );
}

/** What a run has consumed of what it is allowed to. Resuming a stopped run adds a new budget. */
function Budget({ run }: { run: RunDetail }) {
  const { limits } = run.options;
  const worked = useWorked(run);
  const times = Math.max(run.grants, 1);
  const parts = [
    {
      label: "Time",
      used: worked,
      most: limits.run_minutes * 60 * times,
      text: duration,
    },
    {
      label: "Answers from the model",
      used: run.usage.model_calls,
      most: limits.model_calls * times,
      text: count,
    },
    {
      label: "Tokens",
      used: run.usage.prompt_tokens + run.usage.completion_tokens,
      most: limits.tokens * times,
      text: count,
    },
    {
      label: "Correction rounds",
      used: run.iteration,
      most: limits.fix_iterations * times,
      text: count,
    },
  ];
  return (
    <section
      aria-label="Limits of the run"
      className="glass grid animate-rise gap-x-8 gap-y-4 px-5 py-4 sm:grid-cols-2 sm:px-7 xl:grid-cols-4"
    >
      {parts.map(({ label, used, most, text }) => (
        <div key={label}>
          <p className="flex items-baseline justify-between gap-3 text-sm">
            <span className="text-muted">{label}</span>
            <span className="tabular">
              {text(Math.round(used))} <span className="text-faint">of {text(most)}</span>
            </span>
          </p>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-edge" aria-hidden>
            <div
              className={`h-full rounded-full transition-[width] duration-700 ${used >= most ? "bg-bad-mark" : "bg-[#3f9fb5]"}`}
              style={{ width: `${Math.min(100, (100 * used) / most)}%` }}
            />
          </div>
        </div>
      ))}
    </section>
  );
}

function Dependencies({ run }: { run: RunDetail }) {
  const list = useQuery(tasks(run.id));
  const [params, setParams] = useSearchParams();
  const key = params.get("task");
  const task = list.data?.find((item) => item.key === key);
  const done = list.data?.filter((item) => item.status === "completed").length ?? 0;
  return (
    <Panel
      title="Tasks and their dependencies"
      note={list.data?.length ? `${done} of ${list.data.length} completed` : undefined}
    >
      <Loaded from={list}>
        {(items) =>
          items.length ? (
            <TaskGraph
              tasks={items}
              onSelect={(next) => setParams({ task: next }, { replace: true })}
            />
          ) : (
            <Empty title="There is no plan yet">
              The tasks appear when the project planner has divided the design.
            </Empty>
          )
        }
      </Loaded>
      {task && (
        <TaskDialog run={run} task={task} onClose={() => setParams({}, { replace: true })} />
      )}
    </Panel>
  );
}

function Happenings({ runId }: { runId: string }) {
  const log = useQuery(events(runId));
  return (
    <Panel title="Events" note={log.data && count(log.data.length)}>
      <Loaded from={log} lines={8}>
        {(items) => <EventLog events={items} />}
      </Loaded>
    </Panel>
  );
}

function Answers({ runId }: { runId: string }) {
  const calls = useQuery(modelCalls(runId));
  const [open, setOpen] = useState<string>();
  const rejected = calls.data?.filter((call) => call.status === "rejected").length ?? 0;
  return (
    <Panel
      title="Answers of the model"
      note={
        calls.data?.length
          ? `${count(calls.data.length)}${rejected ? `, ${rejected} rejected` : ""}`
          : undefined
      }
      actions={
        <ButtonLink look="quiet" to={`/runs/${runId}/logs?log=questions`}>
          See the list
        </ButtonLink>
      }
    >
      <Loaded from={calls}>
        {(items) =>
          items.length ? (
            <AnswerStrip calls={items} onOpen={setOpen} />
          ) : (
            <p className="text-sm text-muted">No question has been asked yet.</p>
          )
        }
      </Loaded>
      {open && <ModelCallDialog id={open} onClose={() => setOpen(undefined)} />}
    </Panel>
  );
}

const LAST = 8;

function Programs({ runId }: { runId: string }) {
  const list = useQuery(executions(runId));
  return (
    <Panel
      title="Executions in the sandbox"
      note={list.data && plural(list.data.length, "execution")}
      actions={
        <ButtonLink look="quiet" to={`/runs/${runId}/logs?log=executions`}>
          See the list
        </ButtonLink>
      }
    >
      <Loaded from={list}>
        {(items) => <Executions executions={items.slice(-LAST).toReversed()} brief />}
      </Loaded>
    </Panel>
  );
}
