import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ClipboardCheck, Plus, Radar } from "lucide-react";
import { Link } from "react-router";

import { useLiveRun } from "../api/live";
import { dashboard, run as runQuery, system } from "../api/queries";
import type { AgentRole, DashboardOut, RunSummary, Totals } from "../api/types";
import { AgentIcon } from "../components/agents/AgentIcon";
import { BigLine } from "../components/line/RunLine";
import { EventLine } from "../components/run/EventLine";
import { Now } from "../components/run/Now";
import { RunRow } from "../components/run/RunRow";
import { PageHeader } from "../components/shell/PageHeader";
import { ButtonLink, Empty, Figure, Figures, Loaded, Panel, Status } from "../components/ui";
import { AGENT_NAMES } from "../lib/agents";
import { ago, count, duration, exact, percent } from "../lib/format";
import { describeRun, isMoving } from "../lib/states";
import { useWorked } from "../lib/useNow";

export function DashboardPage() {
  const overview = useQuery(dashboard());
  return (
    <>
      <PageHeader
        title="Dashboard"
        actions={
          <ButtonLink to="/new" look="primary" icon={Plus}>
            New project
          </ButtonLink>
        }
      />
      <Loaded from={overview} lines={8}>
        {(data) => (data.totals.runs === 0 ? <FirstVisit /> : <Overview data={data} />)}
      </Loaded>
    </>
  );
}

function Overview({ data }: { data: DashboardOut }) {
  const main = data.active[0] ?? data.recent[0];
  const names = new Map([...data.active, ...data.recent].map((run) => [run.id, run.project_name]));
  return (
    <div className="flex flex-col gap-5">
      {main && <Stage key={main.id} summary={main} />}
      {data.active.length > 1 && (
        <Panel title="Also in progress" note={data.active.length - 1}>
          <ul className="-mx-3">
            {data.active.slice(1).map((run) => (
              <RunRow key={run.id} run={run} />
            ))}
          </ul>
        </Panel>
      )}
      <Ledger totals={data.totals} />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <Panel
            title="Recent runs"
            actions={
              <Link to="/projects" className="link text-sm">
                All projects
              </Link>
            }
          >
            {data.recent.length ? (
              <ul className="-mx-3">
                {data.recent.map((run) => (
                  <RunRow key={run.id} run={run} />
                ))}
              </ul>
            ) : (
              <Empty title="No run has finished yet" />
            )}
          </Panel>
          <Team working={data.working_agents} />
        </div>
        <Panel title="Activity">
          <ol className="-mx-2 max-h-[34rem] overflow-y-auto">
            {data.events.map((event) => (
              <EventLine key={event.seq} event={event} context={names.get(event.run_id)} />
            ))}
          </ol>
        </Panel>
      </div>
    </div>
  );
}

/** The run that matters now: the one in progress or, if there is none, the last one. */
function Stage({ summary }: { summary: RunSummary }) {
  const moving = isMoving(summary);
  const live = useLiveRun(summary.id, moving);
  const detail = useQuery(runQuery(summary.id));
  const { label, tone } = describeRun(live ?? summary);
  const worked = useWorked(live ?? summary);
  return (
    <section
      aria-label={summary.project_name}
      className="glass animate-rise px-5 pt-5 pb-4 sm:px-7"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h2 className="truncate text-xl">
            <Link to={`/runs/${summary.id}`} className="hover:text-hot">
              {summary.project_name}
            </Link>
          </h2>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-faint">
            <Status tone={tone} label={label} />
            <span>
              {duration(Math.round(worked))} of work with {summary.model}
            </span>
            {!moving && summary.finished_at && <span>finished {ago(summary.finished_at)}</span>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {summary.activity === "waiting_approval" ? (
            <ButtonLink to={`/runs/${summary.id}`} look="primary" icon={ClipboardCheck}>
              Review it
            </ButtonLink>
          ) : (
            moving && (
              <ButtonLink to={`/monitor/${summary.id}`} icon={Radar}>
                Follow it
              </ButtonLink>
            )
          )}
          {summary.application_id && (
            <ButtonLink to={`/applications/${summary.application_id}`} icon={ArrowRight}>
              Open the application
            </ButtonLink>
          )}
        </div>
      </div>
      <div className="mt-4">
        <BigLine
          run={live ? { ...summary, ...live } : summary}
          phases={detail.data?.phases ?? []}
        />
      </div>
      {summary.error && !moving && <p className="mt-2 text-sm text-bad">{summary.error}</p>}
      {(summary.activity === "running" || summary.activity === "queued") && (
        <div className="mt-2 border-t border-edge pt-4">
          <Now run={summary} live={live} />
        </div>
      )}
    </section>
  );
}

function Ledger({ totals }: { totals: Totals }) {
  const delivered = totals.verified_applications + totals.partial_applications;
  return (
    <Figures>
      <Figure
        label="Verified applications"
        value={exact(totals.verified_applications)}
        note={
          totals.partial_applications
            ? `and ${totals.partial_applications} delivered with failures`
            : `of ${delivered} delivered`
        }
      />
      <Figure
        label="Tests executed"
        value={count(totals.tests_executed)}
        note={
          totals.tests_executed
            ? `${percent((100 * (totals.tests_executed - totals.tests_failed)) / totals.tests_executed)} passed`
            : "none yet"
        }
      />
      <Figure
        label="Corrections that worked"
        value={exact(totals.corrections_fixed)}
        note={`of ${exact(totals.corrections)} attempted`}
      />
      <Figure
        label="Answers from models"
        value={count(totals.model_calls)}
        note={`${count(totals.tokens)} tokens`}
      />
      <Figure
        label="Time at work"
        value={duration(Math.round(totals.active_seconds))}
        note={`in ${exact(totals.runs)} ${totals.runs === 1 ? "run" : "runs"}`}
      />
    </Figures>
  );
}

function Team({ working }: { working: AgentRole[] }) {
  return (
    <Panel
      title="Agents"
      note={working.length ? `${working.length} working` : "all idle"}
      actions={
        <Link to="/agents" className="link text-sm">
          What each one does
        </Link>
      }
    >
      <ul className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3 2xl:grid-cols-5">
        {(Object.keys(AGENT_NAMES) as AgentRole[]).map((role) => (
          <li key={role}>
            <Link to={`/agents/${role}`} className="group flex items-center gap-3 rounded-lg">
              <AgentIcon agent={role} working={working.includes(role)} />
              <span className="min-w-0 text-sm leading-tight text-muted transition-colors group-hover:text-text">
                {AGENT_NAMES[role]}
                {working.includes(role) && <span className="block text-hot">Working</span>}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function FirstVisit() {
  const { data } = useQuery(system());
  const missing = data?.components.filter((component) => !component.ready) ?? [];
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <Panel title="Nothing has been built yet">
        <div className="max-w-prose text-muted">
          <p>
            Describe a web application in your own words. A team of agents will write its
            requirements, design it, program it and test it, and you will be able to follow every
            step and read every file.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <ButtonLink to="/new" look="primary" icon={Plus}>
              New project
            </ButtonLink>
            <ButtonLink to="/new?demo">Start with the demonstration</ButtonLink>
          </div>
        </div>
      </Panel>
      {missing.length > 0 && (
        <Panel title="Before you start" note={`${missing.length} pending`}>
          <ul className="flex flex-col gap-3">
            {missing.map((component) => (
              <li key={component.key}>
                <Status tone="bad" label={component.name} />
                <p className="mt-0.5 pl-6 text-sm text-faint">{component.detail}</p>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}
