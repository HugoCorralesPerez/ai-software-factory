import { Link } from "react-router";

import type { FindingOut } from "../../api/types";
import { agentName } from "../../lib/agents";
import { plural, sentence } from "../../lib/format";
import type { Tone } from "../../lib/states";
import { Mark, Scroller } from "../ui";

export interface AuditCheck {
  name: string;
  status: string;
  detail: string;
}

const CHECK_TONE: Record<string, Tone> = { passed: "ok", failed: "bad", not_run: "doubt" };
const SEVERITY_TONE: Record<FindingOut["severity"], Tone> = {
  critical: "bad",
  high: "bad",
  medium: "doubt",
  low: "idle",
  info: "idle",
};

/** Checks made by tools: each one is a fact that anybody can repeat. */
export function Checks({ checks }: { checks: AuditCheck[] }) {
  return (
    <ul className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
      {checks.map((check) => (
        <li key={check.name} className="flex gap-2.5">
          <span className="mt-1">
            <Mark tone={CHECK_TONE[check.status] ?? "doubt"} size={13} />
          </span>
          <div className="min-w-0">
            <p>
              {check.name}
              <span className="sr-only">: {sentence(check.status).toLowerCase()}</span>
            </p>
            <p className="text-faint [overflow-wrap:anywhere]">{check.detail}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

/** What the reviewers found. The opinion of a model always quotes the code it speaks about. */
export function Findings({ findings, runId }: { findings: FindingOut[]; runId: string }) {
  const open = findings.filter((finding) => finding.status === "open").length;
  return (
    <>
      <p className="mb-2 text-sm text-muted">
        {plural(findings.length, "finding")}, {open} still open
      </p>
      <ul className="flex flex-col divide-y divide-edge">
        {findings.map((finding) => (
          <li key={finding.id} className="py-4 text-sm first:pt-1 last:pb-0">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="self-center">
                <Mark tone={SEVERITY_TONE[finding.severity]} size={13} />
              </span>
              <h3 className="min-w-0 flex-1 text-[0.9375rem]">{finding.title}</h3>
              <span className="text-faint">
                {sentence(finding.severity)} · {finding.status}
              </span>
            </div>
            <div className="mt-1 pl-[1.6rem]">
              <p className="max-w-[78ch] text-muted">{finding.description}</p>
              {finding.evidence && (
                <Scroller
                  label="The code it speaks about"
                  className="mt-2 rounded-lg border border-edge bg-floor/60 px-3 py-2"
                >
                  <pre className="code">{finding.evidence}</pre>
                </Scroller>
              )}
              {finding.recommendation && (
                <p className="mt-2 max-w-[78ch]">{finding.recommendation}</p>
              )}
              <p className="mt-1.5 text-faint">
                {agentName(finding.agent)},{" "}
                {finding.source.startsWith("tool:")
                  ? `reported by ${finding.source.slice(5)}`
                  : "opinion of the model"}
                {finding.path && (
                  <>
                    {" in "}
                    <Link
                      to={`/runs/${runId}/files?path=${encodeURIComponent(finding.path)}`}
                      className="link font-mono text-xs"
                    >
                      {finding.path}
                      {finding.line ? `:${finding.line}` : ""}
                    </Link>
                  </>
                )}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
