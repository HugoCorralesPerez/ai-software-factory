import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { agents } from "../api/queries";
import type { AgentKind, AgentOut } from "../api/types";
import { AgentIcon } from "../components/agents/AgentIcon";
import { PageHeader } from "../components/shell/PageHeader";
import { Loaded } from "../components/ui";
import { count, plural, roughly } from "../lib/format";

export const KINDS: Record<AgentKind, { label: string; explanation: string }> = {
  model: {
    label: "Language model",
    explanation: "Asks a model, and its answers are checked by tools before they are accepted",
  },
  hybrid: {
    label: "Rules and model",
    explanation: "Does what can be calculated by itself and asks a model only for the rest",
  },
  deterministic: {
    label: "Rules",
    explanation: "Works without a model: the same input always gives the same result",
  },
};

export function AgentsPage() {
  const list = useQuery(agents());
  return (
    <>
      <PageHeader title="Agents">
        Each one has a mission, the tools it may use and the files it may write. One model is enough
        for all of them.
      </PageHeader>
      <Loaded from={list} lines={12}>
        {(items) => (
          <ul className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
            {items.map((agent) => (
              <AgentCard key={agent.role} agent={agent} />
            ))}
          </ul>
        )}
      </Loaded>
    </>
  );
}

function AgentCard({ agent }: { agent: AgentOut }) {
  const working = agent.state === "working";
  const { stats } = agent;
  return (
    <li
      className={`glass relative flex animate-rise flex-col px-5 pt-5 pb-4 transition-colors hover:border-edge-strong ${working ? "!border-hot/45" : ""}`}
    >
      <div className="flex items-start gap-4">
        <AgentIcon agent={agent.role} working={working} size="lg" />
        <div className="min-w-0 flex-1">
          <h2 className="text-[1.0625rem]">
            <Link to={`/agents/${agent.role}`} className="after:absolute after:inset-0">
              {agent.name}
            </Link>
          </h2>
          <p className="mt-0.5 text-sm text-faint">{KINDS[agent.kind].label}</p>
        </div>
        <span className={`text-sm ${working ? "text-hot" : "text-faint"}`}>
          {working ? "Working" : "Idle"}
        </span>
      </div>
      <p className="mt-3 text-sm text-muted">{agent.mission}</p>
      {agent.current && (
        <p className="mt-3 rounded-lg bg-hot/10 px-3 py-2 text-sm">
          {agent.current.title}
          <span className="text-muted"> for {agent.current.project_name}</span>
        </p>
      )}
      <dl className="mt-auto grid grid-cols-2 gap-3 pt-4 text-sm sm:grid-cols-4">
        <Fact
          label="Tasks"
          value={count(stats.tasks_completed)}
          note={stats.tasks_failed ? `${stats.tasks_failed} failed` : "completed"}
        />
        <Fact label="Documents" value={count(stats.documents)} note="written" />
        <Fact
          label="Answers"
          value={agent.kind === "deterministic" ? "None" : count(stats.model_calls)}
          note={
            agent.kind === "deterministic"
              ? "needs no model"
              : `${count(stats.rejected_answers)} rejected`
          }
        />
        <Fact
          label="Model time"
          value={stats.model_calls ? roughly(stats.model_seconds) : "None"}
          note={stats.model_calls ? plural(stats.tokens, "token") : ""}
        />
      </dl>
    </li>
  );
}

function Fact({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div>
      <dt className="text-faint">{label}</dt>
      <dd className="tabular mt-0.5 font-[560]">{value}</dd>
      <dd className="text-xs text-faint">{note}</dd>
    </div>
  );
}
