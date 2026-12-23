import type { Tone } from "../../lib/states";

/** What the platform thought of an answer of the model. */
export const ANSWER_STATUS: Record<string, { label: string; tone: Tone }> = {
  ok: { label: "Accepted", tone: "ok" },
  rejected: { label: "Rejected", tone: "bad" },
  error: { label: "No answer", tone: "bad" },
  pending: { label: "Not checked yet", tone: "idle" },
};
