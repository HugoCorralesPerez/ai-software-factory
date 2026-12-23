import { useEffect, useState } from "react";

import type { RunSummary } from "../api/types";

/** The time, every second while something is moving. */
export function useNow(moving: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!moving) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [moving]);
  return now;
}

/** Seconds of work of a run, counting on from the last figure that was received. */
export function useWorked(run: Pick<RunSummary, "activity" | "active_seconds">): number {
  const running = run.activity === "running";
  const now = useNow(running);
  const [last, setLast] = useState({ seconds: run.active_seconds, at: now });
  if (last.seconds !== run.active_seconds) setLast({ seconds: run.active_seconds, at: now });
  return last.seconds + (running ? Math.max(0, now - last.at) / 1000 : 0);
}
