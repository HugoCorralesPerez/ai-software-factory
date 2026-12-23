import type { PhaseOut, RunState, RunSummary } from "../api/types";

/**
 * The life of a run as a production line. Each stretch is a part of the process, and each loop is a
 * round of corrections: the line goes back over itself because the work did.
 */
export type StationStatus = "done" | "active" | "stopped" | "pending";

export interface Station {
  key: string;
  label: string;
  status: StationStatus;
  /** Seconds spent, when they are known. */
  seconds: number | null;
  loops: number;
}

const STATIONS: { key: string; label: string; states: RunState[] }[] = [
  { key: "analysis", label: "Analysis", states: ["created", "analyzing", "requirements_ready"] },
  { key: "design", label: "Design", states: ["designing", "architecture_ready"] },
  { key: "planning", label: "Plan", states: ["planning"] },
  { key: "development", label: "Development", states: ["developing"] },
  { key: "testing", label: "Testing", states: ["testing", "fixing"] },
  { key: "audit", label: "Audit", states: ["auditing"] },
  { key: "documents", label: "Documents", states: ["documenting"] },
  { key: "release", label: "Release", states: ["releasing"] },
];

type Shape = Pick<RunSummary, "state" | "resume_state" | "iteration" | "application_id">;

/** `worked` are the seconds of work of the run until now, for the phase that has not finished. */
export function stationsOf(run: Shape, phases: PhaseOut[] = [], worked = 0): Station[] {
  const stopped = run.state === "failed" || run.state === "cancelled";
  const current = positionOf(stopped ? (run.resume_state ?? "created") : run.state);
  return STATIONS.map(({ key, label, states }, index) => {
    const visits = phases.filter((phase) => states.includes(phase.state));
    return {
      key,
      label,
      status: statusOf(index, current, run, visits.length > 0),
      seconds: visits.length
        ? visits.reduce((sum, v) => sum + (v.worked_to ?? worked) - v.worked_from, 0)
        : null,
      loops: key === "testing" ? run.iteration : 0,
    };
  });
}

function positionOf(state: RunState): number {
  if (state === "completed") return STATIONS.length;
  return Math.max(
    0,
    STATIONS.findIndex((station) => station.states.includes(state)),
  );
}

function statusOf(index: number, current: number, run: Shape, visited: boolean): StationStatus {
  const stopped = run.state === "failed" || run.state === "cancelled";
  if (index < current) return "done";
  if (index === current) return stopped ? "stopped" : "active";
  // A run that gave up on some test still audits, documents and packs what it has.
  return stopped && (visited || run.application_id !== null) ? "done" : "pending";
}

// Geometry -----------------------------------------------------------------------------------------

export interface Stretch extends Station {
  /** Where it starts and ends, in the units of the drawing. */
  from: number;
  to: number;
  path: string;
}

interface Frame {
  width: number;
  /** Height of the line. Loops grow upwards from here. */
  y: number;
  radius: number;
  /** Least length of a stretch, so that short phases can still be seen and read. */
  least: number;
}

/** Share out the width: a minimum for each stretch, and the rest in proportion to its time. */
export function drawLine(stations: Station[], frame: Frame): Stretch[] {
  const times = stations.map((station) => station.seconds ?? 0);
  const total = times.reduce((sum, value) => sum + value, 0);
  const coils = stations.map((station) => coilWidth(station.loops, frame.radius));
  const fixed = stations.map((_, i) => Math.max(frame.least, (coils[i] ?? 0) + frame.radius * 2));
  const spare = Math.max(0, frame.width - fixed.reduce((sum, value) => sum + value, 0));
  let x = 0;
  return stations.map((station, i) => {
    const share = total > 0 ? (times[i] ?? 0) / total : 1 / stations.length;
    const from = x;
    x += (fixed[i] ?? 0) + spare * share;
    return { ...station, from, to: x, path: stretchPath(from, x, station.loops, frame) };
  });
}

/** From one loop to the next. Side by side while they are few, one over another when they are many. */
function pitch(loops: number, radius: number): number {
  return radius * (loops > 4 ? 0.9 : 2.4);
}

function coilWidth(loops: number, radius: number): number {
  return loops ? radius * 2 + (loops - 1) * pitch(loops, radius) : 0;
}

/** A straight stroke with its loops in the middle, drawn without lifting the pen. */
function stretchPath(from: number, to: number, loops: number, { y, radius }: Frame): string {
  if (!loops) return `M${round(from)} ${round(y)}H${round(to)}`;
  const step = pitch(loops, radius);
  const first = (from + to) / 2 - ((loops - 1) * step) / 2;
  let path = `M${round(from)} ${round(y)}`;
  for (let i = 0; i < loops; i += 1) {
    const x = first + i * step;
    // A circle needs two arcs: one that starts and ends at the same point is not drawn at all.
    path += `H${round(x)}a${radius} ${radius} 0 0 0 0 ${-2 * radius}a${radius} ${radius} 0 0 0 0 ${2 * radius}`;
  }
  return `${path}H${round(to)}`;
}

function round(value: number): number {
  return Math.round(value * 10) / 10;
}
