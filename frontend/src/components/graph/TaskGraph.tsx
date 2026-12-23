import type { TaskOut, TaskStatus } from "../../api/types";
import { columnsOf, essentialEdges } from "../../lib/graph";
import { TASK_STATUS } from "../../lib/states";
import { Mark } from "../ui";
import { Flow } from "./Flow";

const STROKE: Partial<Record<TaskStatus, string>> = {
  completed: "rgb(25 176 164 / 0.6)",
  unverified: "rgb(185 165 82 / 0.6)",
  running: "rgb(224 138 51 / 0.7)",
  failed: "rgb(234 79 92 / 0.6)",
};

/** What each task waits for. */
export function TaskGraph({
  tasks,
  selected,
  onSelect,
}: {
  tasks: TaskOut[];
  selected?: string;
  onSelect?: (key: string) => void;
}) {
  const status = new Map(tasks.map((task) => [task.key, task.status]));
  return (
    <Flow
      label="Dependencies between tasks"
      tall
      follow={tasks.find((task) => task.status === "running")?.key}
      columns={columnsOf(tasks).map((column) =>
        column.map((task) => ({
          id: task.key,
          title: task.title,
          note: `${task.key}, ${TASK_STATUS[task.status].label.toLowerCase()}`,
          mark: <Mark tone={TASK_STATUS[task.status].tone} size={13} />,
          warm: task.status === "running",
        })),
      )}
      edges={essentialEdges(tasks)}
      strokeOf={(edge) => STROKE[status.get(edge.from) ?? "pending"] ?? "rgb(190 225 235 / 0.2)"}
      selected={selected}
      onSelect={onSelect}
    />
  );
}
