import type { ReactNode } from "react";

import type { EventOut } from "../../api/types";
import { agentName } from "../../lib/agents";
import { dateTime, time } from "../../lib/format";
import { AgentIcon } from "../agents/AgentIcon";

const INK: Record<EventOut["level"], string> = {
  info: "text-text",
  success: "text-ok",
  warning: "text-doubt",
  error: "text-bad",
};

/** One entry of the log. */
export function EventLine({ event, context }: { event: EventOut; context?: ReactNode }) {
  return (
    <li className="flex animate-arrive items-start gap-3 rounded-lg px-2 py-1.5">
      <AgentIcon agent={event.agent} size="sm" />
      <div className="min-w-0 flex-1 text-sm leading-snug">
        <p className={`${INK[event.level]} [overflow-wrap:anywhere]`}>{event.message}</p>
        <p className="mt-0.5 text-faint">
          {agentName(event.agent)}
          {context && <> · {context}</>}
        </p>
      </div>
      <time dateTime={event.at} title={dateTime(event.at)} className="text-xs leading-6 text-faint">
        {time(event.at)}
      </time>
    </li>
  );
}
