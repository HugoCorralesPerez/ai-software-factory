import type { ProviderOut, RunState, RunSummary, TaskStatus } from "../api/types";

/** The four things a colour can mean, and "nothing yet". */
export type Tone = "hot" | "ok" | "doubt" | "bad" | "idle";

export const TASK_STATUS: Record<TaskStatus, { label: string; tone: Tone }> = {
  pending: { label: "Pending", tone: "idle" },
  running: { label: "Running", tone: "hot" },
  unverified: { label: "Unverified", tone: "doubt" },
  completed: { label: "Completed", tone: "ok" },
  failed: { label: "Failed", tone: "bad" },
  blocked: { label: "Blocked", tone: "bad" },
  cancelled: { label: "Cancelled", tone: "idle" },
};

export const PHASE_LABEL: Record<RunState, string> = {
  created: "Created",
  analyzing: "Analysing the specification",
  requirements_ready: "Requirements ready",
  designing: "Designing",
  architecture_ready: "Architecture ready",
  planning: "Planning",
  developing: "Developing",
  testing: "Testing",
  fixing: "Correcting",
  auditing: "Auditing",
  documenting: "Documenting",
  releasing: "Releasing",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

type Movement = Pick<RunSummary, "state" | "activity">;

/** One label for a run: what matters most between where it is and whether it moves. */
export function describeRun({ state, activity }: Movement): { label: string; tone: Tone } {
  if (state === "completed") return { label: "Completed", tone: "ok" };
  if (state === "failed") return { label: "Failed", tone: "bad" };
  if (state === "cancelled") return { label: "Cancelled", tone: "idle" };
  switch (activity) {
    case "queued":
      return { label: "Queued", tone: "idle" };
    case "waiting_approval":
      return { label: "Waiting for your review", tone: "doubt" };
    case "interrupted":
      return { label: "Interrupted", tone: "doubt" };
    default:
      return { label: PHASE_LABEL[state], tone: "hot" };
  }
}

/** Whether something can still happen without anybody asking for it. */
export function isMoving({ activity }: Pick<RunSummary, "activity">): boolean {
  return activity === "queued" || activity === "running";
}

export function isFinished({ activity }: Pick<RunSummary, "activity">): boolean {
  return activity === "finished";
}

export const PRIORITY: Record<string, string> = {
  must: "Must have",
  should: "Should have",
  could: "Could have",
};

const PROVIDER: Record<ProviderOut["name"], string> = {
  ollama: "Ollama",
  openai: "OpenAI-compatible server",
  anthropic: "Anthropic",
};

export function providerName(name: string): string {
  return name in PROVIDER ? PROVIDER[name as ProviderOut["name"]] : name;
}
