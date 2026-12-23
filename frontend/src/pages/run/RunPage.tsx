import { useQuery } from "@tanstack/react-query";
import { AppWindow, Radar, RotateCw } from "lucide-react";
import type { ReactNode } from "react";
import { Link, NavLink, useParams } from "react-router";

import { useLiveRun } from "../../api/live";
import { run as runQuery } from "../../api/queries";
import type { RunDetail, RunLive } from "../../api/types";
import { BigLine } from "../../components/line/RunLine";
import { ActionFailure, RunControl } from "../../components/run/actions";
import { ApprovalPanel } from "../../components/run/ApprovalPanel";
import { Now } from "../../components/run/Now";
import { PageHeader } from "../../components/shell/PageHeader";
import { Button, ButtonLink, Empty, Failure, Loading, Status } from "../../components/ui";
import { duration } from "../../lib/format";
import { describeRun, isFinished, isMoving } from "../../lib/states";
import { useWorked } from "../../lib/useNow";
import { useRunAgain } from "../ProjectsPage";
import { AgentsTab } from "./AgentsTab";
import { ArchitectureTab } from "./ArchitectureTab";
import { FilesTab } from "./FilesTab";
import { LogsTab } from "./LogsTab";
import { OverviewTab } from "./OverviewTab";
import { RequirementsTab } from "./RequirementsTab";
import { ResultsTab } from "./ResultsTab";
import { TasksTab } from "./TasksTab";
import { TestsTab } from "./TestsTab";

const TABS: { key: string; label: string; content: (run: RunDetail) => ReactNode }[] = [
  { key: "", label: "Overview", content: (run) => <OverviewTab run={run} /> },
  { key: "requirements", label: "Requirements", content: (run) => <RequirementsTab run={run} /> },
  { key: "architecture", label: "Architecture", content: (run) => <ArchitectureTab run={run} /> },
  { key: "tasks", label: "Tasks", content: (run) => <TasksTab run={run} /> },
  { key: "files", label: "Files", content: (run) => <FilesTab run={run} /> },
  { key: "agents", label: "Agents", content: (run) => <AgentsTab run={run} /> },
  { key: "logs", label: "Logs", content: (run) => <LogsTab run={run} /> },
  { key: "tests", label: "Tests", content: (run) => <TestsTab run={run} /> },
  { key: "results", label: "Results", content: (run) => <ResultsTab run={run} /> },
];

/** Everything about one run of a project. */
export function RunPage() {
  const { runId = "", tab = "" } = useParams();
  const detail = useQuery(runQuery(runId));
  const live = useLiveRun(runId, detail.data ? isMoving(detail.data) : false);
  const current = TABS.find((candidate) => candidate.key === tab);

  if (detail.isError) return <Failure error={detail.error} onRetry={() => void detail.refetch()} />;
  if (!detail.data) return <Loading lines={10} />;
  const run = withLive(detail.data, live);

  return (
    <>
      <RunHeader run={run} />
      <section aria-label="Progress" className="glass mb-5 animate-rise px-5 pt-3 pb-3 sm:px-7">
        <BigLine run={run} phases={run.phases} />
        {isMoving(run) && (
          <div className="border-t border-edge py-3">
            <Now run={run} live={live} />
          </div>
        )}
        {run.error && isFinished(run) && (
          <p className="border-t border-edge py-3 text-sm text-bad">{run.error}</p>
        )}
      </section>
      {run.pending_approval && (
        <div className="mb-5">
          <ApprovalPanel run={run} subject={run.pending_approval} />
        </div>
      )}
      <nav
        aria-label="Parts of the run"
        className="mb-5 flex gap-6 overflow-x-auto overflow-y-hidden border-b border-edge"
      >
        {TABS.map(({ key, label }) => (
          <NavLink key={key} end to={`/runs/${run.id}${key && `/${key}`}`} className="tab">
            {label}
          </NavLink>
        ))}
      </nav>
      {current ? current.content(run) : <Empty title="This part of the run does not exist" />}
    </>
  );
}

/** What the stream says now is more recent than what was read. */
function withLive(run: RunDetail, live: RunLive | null): RunDetail {
  return live ? { ...run, ...live } : run;
}

function RunHeader({ run }: { run: RunDetail }) {
  const { label, tone } = describeRun(run);
  const again = useRunAgain(run.project_id);
  const worked = useWorked(run);
  return (
    <PageHeader
      title={run.project_name}
      above={
        <Link to="/projects" className="link">
          Projects
        </Link>
      }
      actions={
        <>
          {isMoving(run) && (
            <ButtonLink to={`/monitor/${run.id}`} icon={Radar}>
              Follow it
            </ButtonLink>
          )}
          <RunControl run={run} />
          {isFinished(run) && (
            <Button icon={RotateCw} disabled={again.isPending} onClick={() => again.mutate()}>
              Run again
            </Button>
          )}
          {run.application_id && (
            <ButtonLink
              to={`/applications/${run.application_id}`}
              look={run.state === "completed" ? "primary" : undefined}
              icon={AppWindow}
            >
              Open the application
            </ButtonLink>
          )}
          <ActionFailure error={again.error} />
        </>
      }
    >
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        <Status tone={tone} label={label} />
        <span>Run {run.number}</span>
        <span>{duration(Math.round(worked))} of work</span>
        <span>{run.model}</span>
      </p>
    </PageHeader>
  );
}
