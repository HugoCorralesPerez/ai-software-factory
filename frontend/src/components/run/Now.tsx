import type { ProgressOut, RunLive, RunSummary } from "../../api/types";
import { agentName } from "../../lib/agents";
import { count, roughly } from "../../lib/format";
import { PHASE_LABEL } from "../../lib/states";
import { AgentIcon } from "../agents/AgentIcon";

/** What is happening in a run at this very moment. */
export function Now({ run, live }: { run: RunSummary; live: RunLive | null }) {
  if (run.activity === "queued")
    return <p className="text-muted">Waiting for its turn. Runs are done one at a time.</p>;
  if (run.activity !== "running") return null;
  const progress = live?.progress;
  if (progress) return <Writing key={`${progress.agent}${progress.purpose}`} progress={progress} />;
  return (
    <div className="flex items-center gap-3">
      <AgentIcon agent={null} working />
      <div>
        <p className="font-[540]">{PHASE_LABEL[live?.state ?? run.state]}</p>
        <p className="text-sm text-faint">Tools are working: tests, checks and files</p>
      </div>
    </div>
  );
}

/** A model that is answering. `chunks` are the pieces of text received until now. */
function Writing({ progress }: { progress: ProgressOut }) {
  return (
    <div className="flex items-center gap-3" aria-live="polite">
      <AgentIcon agent={progress.agent} working />
      <div className="min-w-0">
        <p className="truncate font-[540]">
          {agentName(progress.agent)}
          <span className="font-normal text-muted"> · {progress.purpose}</span>
        </p>
        <p className="tabular text-sm text-faint">
          {progress.chunks
            ? `${count(progress.chunks)} pieces of text in ${roughly(progress.seconds)}`
            : `Reading its instructions, ${roughly(progress.seconds)}`}
        </p>
      </div>
    </div>
  );
}
