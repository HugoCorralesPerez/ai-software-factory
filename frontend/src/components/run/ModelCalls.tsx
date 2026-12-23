import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { modelCall } from "../../api/queries";
import type { ModelCallOut } from "../../api/types";
import { agentName } from "../../lib/agents";
import { count, dateTime, duration, plural, time } from "../../lib/format";
import type { Tone } from "../../lib/states";
import { Output } from "../code/CodeView";
import { Button, Dialog, Empty, Loaded, Status } from "../ui";
import { ANSWER_STATUS } from "./answers";

const PAGE = 60;

/** Every question that was put to a model, and what the platform thought of the answer. */
export function ModelCalls({ calls, own = false }: { calls: ModelCallOut[]; own?: boolean }) {
  const [open, setOpen] = useState<string>();
  const [shown, setShown] = useState(PAGE);
  if (!calls.length)
    return (
      <Empty title="No model has been asked yet">
        Each question and its answer are kept here, including the ones that were rejected.
      </Empty>
    );
  return (
    <>
      <div className="sideways">
        <table className="data-table">
          <thead>
            <tr>
              <th>Question</th>
              {!own && <th>Agent</th>}
              <th>Answer</th>
              <th className="number">Tokens</th>
              <th className="number">Time</th>
              <th className="number">At</th>
            </tr>
          </thead>
          <tbody>
            {calls.slice(0, shown).map((call) => (
              <tr key={call.id}>
                <td className="min-w-48 [overflow-wrap:anywhere]">
                  <button
                    type="button"
                    className="link cursor-pointer text-left"
                    onClick={() => setOpen(call.id)}
                  >
                    {call.purpose}
                  </button>
                  {call.attempt > 1 && (
                    <span className="text-faint"> · attempt {call.attempt}</span>
                  )}
                </td>
                {!own && <td className="text-muted">{agentName(call.agent)}</td>}
                <td>
                  <Status {...answerStatus(call.status)} />
                </td>
                <td className="number text-muted">{count(call.completion_tokens)}</td>
                <td className="number whitespace-nowrap text-muted">
                  {duration(call.duration_ms / 1000)}
                </td>
                <td className="number text-muted">
                  <time dateTime={call.created_at} title={dateTime(call.created_at)}>
                    {time(call.created_at)}
                  </time>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {calls.length > shown && (
        <Button look="quiet" onClick={() => setShown(shown + PAGE)}>
          Show {plural(Math.min(PAGE, calls.length - shown), "more question")}
        </Button>
      )}
      {open && <ModelCallDialog id={open} onClose={() => setOpen(undefined)} />}
    </>
  );
}

function answerStatus(status: string): { label: string; tone: Tone } {
  return ANSWER_STATUS[status] ?? { label: status, tone: "idle" };
}

export function ModelCallDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const detail = useQuery(modelCall(id));
  return (
    <Dialog title={detail.data?.purpose ?? "Question to the model"} onClose={onClose} wide>
      <Loaded from={detail}>
        {(call) => (
          <div className="flex flex-col gap-5">
            <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
              <Status {...answerStatus(call.status)} />
              <span>{agentName(call.agent)}</span>
              <span>{call.model}</span>
              <span>
                {count(call.prompt_tokens)} tokens read, {count(call.completion_tokens)} written in{" "}
                {duration(call.duration_ms / 1000)}
              </span>
            </p>
            {call.issues.length > 0 && (
              <section aria-label="Why it was rejected">
                <h3 className="mb-2 text-sm text-muted">Why it was rejected</h3>
                <ul className="flex flex-col gap-1.5 text-sm">
                  {call.issues.map((issue, index) => (
                    <li key={index} className="border-l-2 border-bad-mark/60 pl-3">
                      <span className="whitespace-pre-wrap [overflow-wrap:anywhere]">{issue}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <Output label="Answer" text={call.response} />
            {call.messages.map((message, index) => (
              <Output
                key={index}
                label={message.role === "assistant" ? "Its previous answer" : "Question"}
                text={message.content ?? ""}
              />
            ))}
            <Output label="Instructions of the agent" text={call.system} />
          </div>
        )}
      </Loaded>
    </Dialog>
  );
}
