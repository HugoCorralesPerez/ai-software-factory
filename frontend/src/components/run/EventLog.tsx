import { type ReactNode, useEffect, useRef, useState } from "react";

import type { EventOut } from "../../api/types";
import { agentName } from "../../lib/agents";
import { Button, Empty } from "../ui";
import { EventLine } from "./EventLine";
import { TOPICS } from "./events";

const PAGE = 200;

/** Everything that happened in a run, newest first, with filters. */
export function EventLog({ events, tall = false }: { events: EventOut[]; tall?: boolean }) {
  const [topic, setTopic] = useState("all");
  const [agent, setAgent] = useState("");
  const [text, setText] = useState("");
  const [shown, setShown] = useState(PAGE);
  const includes = TOPICS.find((candidate) => candidate.key === topic)?.includes;
  const wanted = text.trim().toLowerCase();
  const found = events
    .filter(
      (event) =>
        includes?.(event) &&
        (!agent || (event.agent ?? "platform") === agent) &&
        (!wanted || event.message.toLowerCase().includes(wanted)),
    )
    .toReversed();
  const agents = [...new Set(events.map((event) => event.agent ?? "platform"))];

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <search aria-label="Filter the events" className="flex flex-wrap items-center gap-2">
        {TOPICS.map((option) => (
          <button
            key={option.key}
            type="button"
            className="chip"
            aria-pressed={topic === option.key}
            onClick={() => setTopic(option.key)}
          >
            {option.label}
          </button>
        ))}
        <span className="ml-auto flex flex-wrap gap-2">
          <select
            aria-label="Agent"
            className="field !min-h-8 !w-auto !py-0 !text-[0.8125rem]"
            value={agent}
            onChange={(event) => setAgent(event.target.value)}
          >
            <option value="">All agents</option>
            {agents.map((role) => (
              <option key={role} value={role}>
                {agentName(role)}
              </option>
            ))}
          </select>
          <input
            type="search"
            aria-label="Text"
            placeholder="Search"
            className="field !min-h-8 !w-40 !py-0 !text-[0.8125rem]"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </span>
      </search>
      {found.length ? (
        <ScrollTop className={tall ? "" : "max-h-[34rem]"} first={found[0]?.seq}>
          <ol className="-mx-2">
            {found.slice(0, shown).map((event) => (
              <EventLine key={event.seq} event={event} />
            ))}
          </ol>
          {found.length > shown && (
            <Button look="quiet" onClick={() => setShown(shown + PAGE)}>
              Show earlier events
            </Button>
          )}
        </ScrollTop>
      ) : (
        <Empty
          title={events.length ? "No event matches the filters" : "Nothing has happened yet"}
        />
      )}
    </div>
  );
}

/** Keep new entries in sight, unless the reader has scrolled away from the top. */
function ScrollTop({
  children,
  className,
  first,
}: {
  children: ReactNode;
  className: string;
  first: number | undefined;
}) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (box.current && box.current.scrollTop < 80) box.current.scrollTo?.({ top: 0 });
  }, [first]);
  return (
    <div ref={box} className={`overflow-y-auto ${className}`}>
      {children}
    </div>
  );
}
