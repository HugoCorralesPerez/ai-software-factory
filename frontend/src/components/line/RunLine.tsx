import type { PhaseOut, RunSummary } from "../../api/types";
import { plural, roughly } from "../../lib/format";
import {
  drawLine,
  type Station,
  stationsOf,
  type StationStatus,
  type Stretch,
} from "../../lib/line";
import { useWorked } from "../../lib/useNow";
import { useWidth } from "../../lib/useWidth";

type LineRun = Pick<
  RunSummary,
  "state" | "activity" | "resume_state" | "iteration" | "application_id" | "active_seconds"
>;

/** The line of a run in a list: where it is and how many times it had to go back. */
export function SmallLine({ run, width = 220 }: { run: LineRun; width?: number }) {
  const stations = stationsOf(run);
  const frame = { width: width - 12, y: 20, radius: 6, least: 14 };
  const stretches = drawLine(stations, frame);
  return (
    <svg
      viewBox={`-6 0 ${width} 28`}
      width={width}
      height={28}
      className="max-w-full flex-none"
      role="img"
      aria-label={summary(run, stations)}
      fill="none"
    >
      <Strokes stretches={stretches} y={frame.y} end={frame.width} moving={isWarm(run)} />
      {stretches.map((stretch) => (
        <circle
          key={stretch.key}
          className="station"
          data-status={stretch.status === "active" ? "pending" : stretch.status}
          cx={stretch.to}
          cy={frame.y}
          r={3}
        />
      ))}
    </svg>
  );
}

/** The line of a run as the main character of a page, with the time each part took. */
export function BigLine({ run, phases }: { run: LineRun; phases: PhaseOut[] }) {
  const [box, width] = useWidth(960);
  const stations = stationsOf(run, phases, useWorked(run));
  return (
    <div ref={box} className="w-full">
      {width < 720 ? (
        <StationList stations={stations} run={run} />
      ) : (
        <WideLine stations={stations} run={run} width={width} />
      )}
    </div>
  );
}

function WideLine({ stations, run, width }: { stations: Station[]; run: LineRun; width: number }) {
  const frame = { width: width - 16, y: 52, radius: 13, least: 88 };
  const stretches = drawLine(stations, frame);
  return (
    <svg
      viewBox={`-8 0 ${width} 112`}
      width="100%"
      height={112}
      role="img"
      aria-label={summary(run, stations)}
      fill="none"
    >
      <Strokes stretches={stretches} y={frame.y} end={frame.width} moving={isWarm(run)} />
      {stretches.map((stretch) => (
        <g key={stretch.key}>
          <circle
            className="station"
            data-status={stretch.status === "active" ? "pending" : stretch.status}
            cx={stretch.to}
            cy={frame.y}
            r={5}
          />
          <text
            x={stretch.from + 2}
            y={78}
            className={`text-[13px] font-[580] ${INK[stretch.status]}`}
          >
            {stretch.label}
          </text>
          <text x={stretch.from + 2} y={96} className="tabular fill-faint text-[12.5px]">
            {stretch.seconds === null ? "" : roughly(stretch.seconds)}
          </text>
        </g>
      ))}
    </svg>
  );
}

const INK: Record<StationStatus, string> = {
  done: "fill-text",
  active: "fill-hot",
  stopped: "fill-bad",
  pending: "fill-faint",
};

function StationList({ stations, run }: { stations: Station[]; run: LineRun }) {
  return (
    <ol className="flex flex-col gap-0" aria-label={summary(run, stations)}>
      {stations.map((station) => (
        <li key={station.key} className="flex items-center gap-3 py-1 text-sm">
          <svg width="14" height="14" className="overflow-visible" aria-hidden>
            <circle className="station" data-status={station.status} cx="7" cy="7" r="5" />
          </svg>
          <span className={station.status === "pending" ? "text-faint" : ""}>{station.label}</span>
          {station.loops > 0 && (
            <span className="text-faint">{plural(station.loops, "correction")}</span>
          )}
          <span className="tabular ml-auto text-faint">
            {station.seconds === null ? "" : roughly(station.seconds)}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Strokes({
  stretches,
  y,
  end,
  moving,
}: {
  stretches: Stretch[];
  y: number;
  end: number;
  moving: boolean;
}) {
  const active = stretches.find((stretch) => stretch.status === "active");
  return (
    <g className={moving ? "" : "line-paused"}>
      <path className="line-track" d={`M0 ${y}H${end}`} />
      {stretches
        .filter((stretch) => stretch.status === "done" || stretch.status === "stopped")
        .map((stretch) => (
          <path
            key={stretch.key}
            pathLength={1}
            className={`line-done line-draw ${stretch.status === "stopped" ? "line-stopped" : ""}`}
            d={stretch.path}
          />
        ))}
      {active && (
        <>
          <path className="line-hot" d={active.path} opacity={moving ? 1 : 0.45} />
          <path className="line-flow" d={active.path} />
        </>
      )}
    </g>
  );
}

function isWarm(run: LineRun): boolean {
  return run.activity === "running";
}

function summary(run: LineRun, stations: Station[]): string {
  const active = stations.find((station) => station.status === "active");
  const stopped = stations.find((station) => station.status === "stopped");
  const done = stations.filter((station) => station.status === "done").length;
  const where = active
    ? `in ${active.label.toLowerCase()}`
    : stopped
      ? `stopped in ${stopped.label.toLowerCase()}`
      : "finished";
  const loops = run.iteration ? `, ${plural(run.iteration, "round")} of corrections` : "";
  return `${done} of ${stations.length} parts done, ${where}${loops}`;
}
