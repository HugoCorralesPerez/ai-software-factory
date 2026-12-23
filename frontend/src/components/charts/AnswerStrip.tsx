import { useState } from "react";

import type { ModelCallOut } from "../../api/types";
import { agentName } from "../../lib/agents";
import { count, duration, time } from "../../lib/format";
import { ANSWER_STATUS } from "../run/answers";
import { Mark } from "../ui";

const FILL: Record<string, string> = {
  ok: "var(--color-ok-mark)",
  rejected: "var(--color-bad-mark)",
  error: "var(--color-bad-mark)",
};

/** The questions to the model in the order they were asked. The height is the time each took. */
export function AnswerStrip({
  calls,
  onOpen,
}: {
  calls: ModelCallOut[];
  onOpen: (id: string) => void;
}) {
  const [pointed, setPointed] = useState<number>();
  const longest = Math.max(...calls.map((call) => call.duration_ms), 1);
  const active = pointed === undefined ? undefined : calls[pointed];
  const place = ((pointed ?? 0) + 0.5) / calls.length;

  return (
    <div>
      <div className="relative">
        <ol
          aria-label="Time of each answer"
          className="flex h-24 items-end border-b border-edge-strong"
        >
          {calls.map((call, index) => (
            <li key={call.id} className="h-full max-w-7 min-w-0 flex-1">
              <button
                type="button"
                aria-label={`${call.purpose}, ${agentName(call.agent)}: ${labelOf(call)}, ${duration(call.duration_ms / 1000)}`}
                className={`flex h-full w-full cursor-pointer items-end px-px transition-opacity ${pointed === undefined || pointed === index ? "" : "opacity-50"}`}
                onMouseEnter={() => setPointed(index)}
                onMouseLeave={() => setPointed(undefined)}
                onFocus={() => setPointed(index)}
                onBlur={() => setPointed(undefined)}
                onClick={() => onOpen(call.id)}
              >
                <span
                  className="block w-full rounded-t-[3px]"
                  style={{
                    height: `${Math.max(3, (100 * call.duration_ms) / longest)}%`,
                    background: FILL[call.status] ?? "var(--color-faint)",
                  }}
                />
              </button>
            </li>
          ))}
        </ol>
        {active && (
          <div
            role="presentation"
            className="pointer-events-none absolute bottom-full z-10 mb-2 w-max max-w-72 rounded-lg border border-edge-strong bg-raised px-3 py-2 text-sm shadow-xl"
            style={
              place > 0.5
                ? { right: `${100 * (1 - place)}%` }
                : { left: `min(${100 * place}%, ${(pointed ?? 0) * 1.75}rem)` }
            }
          >
            <p className="font-[540] [overflow-wrap:anywhere]">{active.purpose}</p>
            <p className="text-muted">
              {agentName(active.agent)}
              {active.attempt > 1 && `, attempt ${active.attempt}`}
            </p>
            <p className="mt-1 flex items-center gap-2 text-muted">
              <Mark tone={ANSWER_STATUS[active.status]?.tone ?? "idle"} size={12} />
              {labelOf(active)}, {duration(active.duration_ms / 1000)},{" "}
              {count(active.completion_tokens)} tokens
            </p>
          </div>
        )}
      </div>
      <div className="mt-2.5 flex flex-wrap justify-between gap-x-6 gap-y-1 text-sm text-faint">
        <ul className="flex flex-wrap gap-x-5">
          {[
            { label: "Accepted", fill: FILL.ok },
            { label: "Rejected", fill: FILL.rejected },
          ].map((item) => (
            <li key={item.label} className="flex items-center gap-2">
              <span
                aria-hidden
                className="size-2.5 rounded-[3px]"
                style={{ background: item.fill }}
              />
              {item.label}
            </li>
          ))}
        </ul>
        {calls[0] && (
          <p className="tabular">
            From {time(calls[0].created_at)}, the longest took {duration(longest / 1000)}
          </p>
        )}
      </div>
    </div>
  );
}

function labelOf(call: ModelCallOut): string {
  return ANSWER_STATUS[call.status]?.label ?? call.status;
}
