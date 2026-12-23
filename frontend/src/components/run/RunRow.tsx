import { Link } from "react-router";

import type { RunSummary } from "../../api/types";
import { ago, dateTime, roughly } from "../../lib/format";
import { describeRun } from "../../lib/states";
import { SmallLine } from "../line/RunLine";
import { Status } from "../ui";

/** A run in a list. */
export function RunRow({ run, named = true }: { run: RunSummary; named?: boolean }) {
  const { label, tone } = describeRun(run);
  return (
    <li>
      <Link
        to={`/runs/${run.id}`}
        className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 gap-y-1 rounded-xl px-3 py-3 transition-colors hover:bg-edge/40 sm:grid-cols-[minmax(0,1fr)_auto_10rem]"
      >
        <span className="min-w-0">
          <span className="block truncate font-[560]">
            {named ? run.project_name : `Run ${run.number}`}
            {named && run.number > 1 && <span className="text-faint"> · run {run.number}</span>}
          </span>
          <span className="block truncate text-sm text-faint">
            <time dateTime={run.created_at} title={dateTime(run.created_at)}>
              {ago(run.created_at)}
            </time>
            {run.active_seconds > 0 && <> · {roughly(run.active_seconds)}</>}
            {` · ${run.model}`}
          </span>
        </span>
        <span className="hidden sm:block">
          <SmallLine run={run} width={210} />
        </span>
        <Status tone={tone} label={label} className="justify-self-end sm:justify-self-start" />
      </Link>
    </li>
  );
}
