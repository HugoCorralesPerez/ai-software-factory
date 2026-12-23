import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { execution } from "../../api/queries";
import type { ExecutionOut } from "../../api/types";
import { count, dateTime, duration, time } from "../../lib/format";
import type { Tone } from "../../lib/states";
import { Output } from "../code/CodeView";
import { Button, Dialog, Empty, Loaded, Status } from "../ui";

const PAGE = 60;

/** Programs that ran inside the sandbox. */
export function Executions({
  executions,
  brief = false,
}: {
  executions: ExecutionOut[];
  /** Only the essential, for narrow places. */
  brief?: boolean;
}) {
  const [open, setOpen] = useState<string>();
  const [failed, setFailed] = useState(false);
  const [shown, setShown] = useState(PAGE);
  if (!executions.length)
    return (
      <Empty title="Nothing has been executed yet">
        Compilers, linters, tests and the generated application run inside the sandbox, and each
        execution is kept here with its output.
      </Empty>
    );
  const found = failed ? executions.filter((item) => describe(item).tone !== "ok") : executions;
  return (
    <div className="flex flex-col gap-3">
      {!brief && (
        <div>
          <button
            type="button"
            className="chip"
            aria-pressed={failed}
            onClick={() => setFailed(!failed)}
          >
            Only the ones that did not end well
          </button>
        </div>
      )}
      <div className="sideways">
        <table className="data-table">
          <thead>
            <tr>
              <th>Purpose</th>
              <th>Result</th>
              {!brief && <th className="number">Memory</th>}
              <th className="number">Time</th>
              <th className="number">At</th>
            </tr>
          </thead>
          <tbody>
            {found.slice(0, shown).map((item) => (
              <tr key={item.id}>
                <td className="min-w-52">
                  <button
                    type="button"
                    className="link cursor-pointer text-left"
                    onClick={() => setOpen(item.id)}
                  >
                    {item.purpose}
                  </button>
                </td>
                <td>
                  <Status {...describe(item)} />
                </td>
                {!brief && <td className="number whitespace-nowrap text-muted">{memory(item)}</td>}
                <td className="number whitespace-nowrap text-muted">
                  {duration(item.duration_ms / 1000)}
                </td>
                <td className="number text-muted">
                  <time dateTime={item.created_at} title={dateTime(item.created_at)}>
                    {time(item.created_at)}
                  </time>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {found.length > shown && (
        <Button look="quiet" onClick={() => setShown(shown + PAGE)}>
          Show more
        </Button>
      )}
      {open && <ExecutionDialog id={open} onClose={() => setOpen(undefined)} />}
    </div>
  );
}

/** It is sampled ten times a second, so the shortest programs end before anybody looks. */
function memory({ peak_memory_mb }: ExecutionOut): string {
  return peak_memory_mb ? `${count(peak_memory_mb)} MB` : "Not measured";
}

function describe({ outcome, exit_code }: ExecutionOut): { label: string; tone: Tone } {
  if (outcome !== "exited") return { label: OUTCOME[outcome] ?? outcome, tone: "bad" };
  return exit_code === 0
    ? { label: "Finished", tone: "ok" }
    : { label: `Exit code ${exit_code}`, tone: "doubt" };
}

const OUTCOME: Record<string, string> = {
  timeout: "Took too long",
  memory_limit: "Used too much memory",
  process_limit: "Started too many processes",
  stopped: "Stopped",
};

function ExecutionDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const detail = useQuery(execution(id));
  return (
    <Dialog title={detail.data?.purpose ?? "Execution"} onClose={onClose} wide>
      <Loaded from={detail}>
        {(item) => (
          <div className="flex flex-col gap-5">
            <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
              <Status {...describe(item)} />
              <span>{duration(item.duration_ms / 1000)}</span>
              <span>Memory: {memory(item).toLowerCase()}</span>
              <span>isolated with {item.backend}</span>
            </p>
            <Output label="Command" text={item.command} />
            <Output label="Output" text={item.stdout} />
            <Output label="Errors" text={item.stderr} />
            {!item.stdout.trim() && !item.stderr.trim() && (
              <p className="text-sm text-muted">It wrote nothing.</p>
            )}
          </div>
        )}
      </Loaded>
    </Dialog>
  );
}
