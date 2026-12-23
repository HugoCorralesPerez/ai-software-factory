import type { PhaseOut, RunState } from "../api/types";
import { run } from "../test/samples";
import { drawLine, stationsOf } from "./line";

const phase = (state: RunState, from: number, to: number | null): PhaseOut => ({
  state,
  started_at: "",
  finished_at: null,
  worked_from: from,
  worked_to: to,
});

const statuses = (...args: Parameters<typeof stationsOf>) =>
  Object.fromEntries(stationsOf(...args).map(({ key, status }) => [key, status]));

test("a run that works is active in one place", () => {
  const found = statuses(run({ state: "developing" }));
  expect(found).toMatchObject({ planning: "done", development: "active", testing: "pending" });
});

test("a run that waits is still where it was", () => {
  const waiting = run({ state: "requirements_ready", activity: "waiting_approval" });
  expect(statuses(waiting)).toMatchObject({ analysis: "active", design: "pending" });
});

test("a run that failed is stopped where the problem was, not at the end", () => {
  const failed = run({ state: "failed", activity: "finished", resume_state: "testing" });
  expect(statuses(failed)).toMatchObject({ development: "done", testing: "stopped" });
  expect(statuses(failed).audit).toBe("pending");
});

test("what a run did after giving up on a test is shown as done", () => {
  const partial = run({ state: "failed", resume_state: "testing", application_id: "app_1" });
  expect(statuses(partial)).toMatchObject({ testing: "stopped", audit: "done", release: "done" });
});

test("a station adds up every visit, and the open one lasts until now", () => {
  const phases = [
    phase("testing", 10, 14),
    phase("fixing", 14, 20),
    phase("testing", 20, null),
    phase("developing", 2, 10),
  ];
  const stations = stationsOf(run({ state: "testing", iteration: 1 }), phases, 23);
  const seconds = Object.fromEntries(stations.map((s) => [s.key, s.seconds]));
  expect(seconds).toMatchObject({ development: 8, testing: 13, audit: null });
  expect(stations.find((s) => s.key === "testing")?.loops).toBe(1);
});

test("the line fills its width, gives more to what takes longer and loops once per round", () => {
  const phases = [phase("developing", 0, 90), phase("testing", 90, 100)];
  const stations = stationsOf(run({ state: "testing", iteration: 3 }), phases, 100);
  const line = drawLine(stations, { width: 1000, y: 40, radius: 10, least: 60 });
  const length = (key: string) => {
    const found = line.find((stretch) => stretch.key === key);
    return found ? found.to - found.from : 0;
  };
  expect(line[0]?.from).toBe(0);
  expect(line.at(-1)?.to).toBeCloseTo(1000);
  expect(length("development")).toBeGreaterThan(length("testing"));
  expect(Math.min(...line.map((stretch) => stretch.to - stretch.from))).toBeGreaterThanOrEqual(60);
  const arcs = line.find((stretch) => stretch.key === "testing")?.path.match(/a10 10/g);
  expect(arcs).toHaveLength(6);
});
