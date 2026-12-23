import { type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, useSyncExternalStore } from "react";

import { API } from "./client";
import type { EventOut, RunLive } from "./types";

/** What has to be read again when something of each kind happens in a run. */
const WORK = ["model-calls", "executions"];
const AFFECTED: Record<string, string[]> = {
  phase: ["detail", "tasks", "artifacts", ...WORK],
  activity: ["detail"],
  approval: ["detail", "artifacts"],
  artifact: ["artifacts", ...WORK],
  task: ["detail", "tasks", ...WORK],
  files: ["files", "changes", ...WORK],
  tests: ["detail", "tests", ...WORK],
  fix: ["fixes", "tests", ...WORK],
  audit: ["findings", ...WORK],
  security: ["findings", ...WORK],
  model: ["model-calls"],
};
const REFRESH_MS = 600;

/**
 * Follow a run while it moves. New events are added to the cache of `events(runId)`, and whatever
 * they affect is read again. Returns what the model is writing at this moment.
 */
export function useLiveRun(runId: string, moving: boolean): RunLive | null {
  const client = useQueryClient();
  const visible = usePageVisible();
  const [live, setLive] = useState<RunLive | null>(null);

  useEffect(() => {
    if (!moving || !visible) return;
    const key = ["run", runId, "events"];
    const after = client.getQueryData<EventOut[]>(key)?.at(-1)?.seq ?? 0;
    const refresher = new Refresher(client, runId);
    const stop = listen(`${API}/runs/${runId}/stream?after=${after}`, {
      log(events) {
        client.setQueryData<EventOut[]>(key, (known) => append(known, events));
        refresher.note(events);
      },
      live: setLive,
    });
    return () => {
      stop();
      refresher.flush();
      setLive(null);
    };
  }, [client, runId, moving, visible]);

  return live;
}

/** Keep the overviews up to date with whatever happens in any run. */
export function useLiveOverview(after: number | undefined) {
  const client = useQueryClient();
  const visible = usePageVisible();
  const ready = after !== undefined && visible;

  useEffect(() => {
    if (!ready) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = () => {
      timer = undefined;
      for (const name of ["dashboard", "agents", "projects", "runs", "applications", "testing"])
        void client.invalidateQueries({ queryKey: [name] });
    };
    const stop = listen(`${API}/stream?after=${after}`, {
      log: () => {
        timer ??= setTimeout(refresh, REFRESH_MS);
      },
    });
    return () => {
      stop();
      clearTimeout(timer);
    };
    // The position only matters to open the stream. Afterwards the stream keeps its own.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [client, ready]);
}

/**
 * Browsers share six connections between every tab of the same site, and a stream takes one for as
 * long as it is open. A tab nobody is looking at gives its own back.
 */
function usePageVisible(): boolean {
  return useSyncExternalStore(
    (notify) => {
      document.addEventListener("visibilitychange", notify);
      return () => document.removeEventListener("visibilitychange", notify);
    },
    () => document.visibilityState !== "hidden",
  );
}

type Handlers = { log: (events: EventOut[]) => void; live?: (live: RunLive) => void };

/** Open a stream. Events that arrive together are delivered together. */
function listen(url: string, handlers: Handlers): () => void {
  const source = new EventSource(url);
  let waiting: EventOut[] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  const deliver = () => {
    timer = undefined;
    const events = waiting;
    waiting = [];
    handlers.log(events);
  };
  source.addEventListener("log", (message: MessageEvent<string>) => {
    waiting.push(JSON.parse(message.data) as EventOut);
    timer ??= setTimeout(deliver, 30);
  });
  source.addEventListener("live", (message: MessageEvent<string>) => {
    handlers.live?.(JSON.parse(message.data) as RunLive);
  });
  return () => {
    clearTimeout(timer);
    source.close();
  };
}

/** The browser may repeat events after a reconnection. */
function append(known: EventOut[] | undefined, events: EventOut[]): EventOut[] {
  const last = known?.at(-1)?.seq ?? 0;
  return [...(known ?? []), ...events.filter((event) => event.seq > last)];
}

class Refresher {
  private parts = new Set<string>();
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly client: QueryClient,
    private readonly runId: string,
  ) {}

  note(events: EventOut[]) {
    for (const event of events)
      for (const part of AFFECTED[event.kind] ?? ["detail"]) this.parts.add(part);
    this.timer ??= setTimeout(() => this.flush(), REFRESH_MS);
  }

  flush() {
    clearTimeout(this.timer);
    this.timer = undefined;
    for (const part of this.parts)
      void this.client.invalidateQueries({ queryKey: ["run", this.runId, part] });
    this.parts.clear();
  }
}
