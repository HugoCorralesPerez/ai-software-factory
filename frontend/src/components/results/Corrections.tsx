import { useState } from "react";

import type { FileChangeOut, FixAttemptOut } from "../../api/types";
import { ChangeDialog } from "../code/ChangeDialog";
import { agentName } from "../../lib/agents";
import { dateTime, plural } from "../../lib/format";
import type { Tone } from "../../lib/states";
import { Output } from "../code/CodeView";
import { Dialog, Empty, Status } from "../ui";

const OUTCOME: Record<string, { label: string; tone: Tone }> = {
  fixed: { label: "Fixed", tone: "ok" },
  improved: { label: "Helped", tone: "doubt" },
  reverted: { label: "Undone", tone: "bad" },
  unchanged: { label: "Nothing changed", tone: "bad" },
  rejected: { label: "Answer rejected", tone: "bad" },
};

/** Every attempt to correct a failure, including the ones that did not work. */
export function Corrections({
  fixes,
  changes,
}: {
  fixes: FixAttemptOut[];
  changes: FileChangeOut[];
}) {
  const [open, setOpen] = useState<FixAttemptOut>();
  const [diff, setDiff] = useState<FileChangeOut>();
  if (!fixes.length)
    return (
      <Empty title="No correction has been needed">
        When a test fails, the agent that wrote the file receives the error and tries to correct the
        cause. Tests are never changed.
      </Empty>
    );
  const rounds = [...new Set(fixes.map((fix) => fix.iteration))];
  return (
    <>
      <div className="flex flex-col gap-5">
        {rounds.map((round) => {
          const attempts = fixes.filter((fix) => fix.iteration === round);
          return (
            <section key={round} aria-label={`Round ${round}`}>
              <h3 className="mb-1 text-sm text-muted">
                Round {round}, {plural(attempts.length, "attempt")}
              </h3>
              <ul className="flex flex-col divide-y divide-edge">
                {attempts.map((fix) => (
                  <li key={fix.id} className="flex flex-wrap items-start gap-x-5 gap-y-1 py-3">
                    <div className="min-w-0 flex-1 basis-64 text-sm">
                      <button
                        type="button"
                        className="link cursor-pointer text-left font-mono text-xs [overflow-wrap:anywhere]"
                        onClick={() => setOpen(fix)}
                      >
                        {fix.path}
                      </button>
                      <p className="mt-0.5 line-clamp-1 text-muted">{fix.failure.split("\n")[0]}</p>
                      <p className="text-faint">{fix.result}</p>
                    </div>
                    <Status {...outcomeOf(fix)} />
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
      {open && (
        <Dialog title={open.path} onClose={() => setOpen(undefined)} wide>
          <div className="flex flex-col gap-5">
            <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
              <Status {...outcomeOf(open)} />
              <span>{agentName(open.agent)}</span>
              <span>{dateTime(open.created_at)}</span>
            </p>
            <Output label="What failed" text={open.failure} />
            {open.diagnosis && <Output label="Diagnosis" text={open.diagnosis} />}
            <Output label="Result" text={open.result} />
            <Applied fix={open} changes={changes} onOpen={setDiff} />
          </div>
        </Dialog>
      )}
      {diff && <ChangeDialog change={diff} onClose={() => setDiff(undefined)} />}
    </>
  );
}

/** The change that was kept, when there was one. */
function Applied({
  fix,
  changes,
  onOpen,
}: {
  fix: FixAttemptOut;
  changes: FileChangeOut[];
  onOpen: (change: FileChangeOut) => void;
}) {
  const change = changes.find(
    (item) => item.path === fix.path && item.reason.startsWith(`Correction ${fix.iteration}:`),
  );
  if (!change || !["fixed", "improved"].includes(fix.outcome)) return null;
  return (
    <button
      type="button"
      className="link cursor-pointer self-start text-sm"
      onClick={() => onOpen(change)}
    >
      See what changed in the file
    </button>
  );
}

function outcomeOf(fix: FixAttemptOut): { label: string; tone: Tone } {
  return OUTCOME[fix.outcome] ?? { label: fix.outcome, tone: "idle" };
}
