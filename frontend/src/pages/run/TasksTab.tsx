import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { tasks } from "../../api/queries";
import type { RunDetail, TaskOut } from "../../api/types";
import { TaskGraph } from "../../components/graph/TaskGraph";
import { Empty, Loaded, Panel, Status } from "../../components/ui";
import { agentName } from "../../lib/agents";
import { between, duration } from "../../lib/format";
import { TASK_STATUS } from "../../lib/states";
import { TaskDialog } from "./TaskDialog";

export function TasksTab({ run }: { run: RunDetail }) {
  const list = useQuery(tasks(run.id));
  const [params, setParams] = useSearchParams();
  const selected = params.get("task") ?? undefined;
  const choose = (key?: string) => setParams(key ? { task: key } : {}, { replace: true });
  return (
    <Loaded from={list} lines={8}>
      {(items) => {
        if (!items.length)
          return (
            <Panel>
              <Empty title="There is no plan yet">
                The project planner divides the design into tasks before the development starts.
              </Empty>
            </Panel>
          );
        const task = items.find((item) => item.key === selected);
        return (
          <div className="flex flex-col gap-5">
            <Panel title="Dependencies" note="from left to right">
              <TaskGraph tasks={items} onSelect={choose} />
            </Panel>
            <Panel title="Tasks" note={items.length} flush>
              <TaskTable tasks={items} onSelect={choose} />
            </Panel>
            {task && <TaskDialog run={run} task={task} onClose={() => choose()} />}
          </div>
        );
      }}
    </Loaded>
  );
}

function TaskTable({
  tasks: items,
  onSelect,
}: {
  tasks: TaskOut[];
  onSelect: (key: string) => void;
}) {
  const [status, setStatus] = useState<string>();
  const present = [...new Set(items.map((item) => item.status))];
  return (
    <>
      <div className="flex flex-wrap gap-2 px-5 pb-3">
        {present.map((value) => (
          <button
            key={value}
            type="button"
            className="chip"
            aria-pressed={status === value}
            onClick={() => setStatus(status === value ? undefined : value)}
          >
            {TASK_STATUS[value].label}
          </button>
        ))}
      </div>
      <div className="sideways px-2">
        <table className="data-table">
          <thead>
            <tr>
              <th>Task</th>
              <th>Agent</th>
              <th>Status</th>
              <th>Result</th>
              <th className="number">Time</th>
            </tr>
          </thead>
          <tbody>
            {items
              .filter((item) => !status || item.status === status)
              .map((item) => (
                <tr key={item.id}>
                  <td className="min-w-60">
                    <button
                      type="button"
                      className="link cursor-pointer text-left"
                      onClick={() => onSelect(item.key)}
                    >
                      {item.title}
                    </button>
                    <span className="block font-mono text-xs text-faint">{item.key}</span>
                  </td>
                  <td className="whitespace-nowrap text-muted">{agentName(item.agent)}</td>
                  <td>
                    <Status {...TASK_STATUS[item.status]} />
                  </td>
                  <td className="max-w-md min-w-52 text-muted">
                    <span className="line-clamp-2">{item.error ?? item.summary}</span>
                  </td>
                  <td className="number whitespace-nowrap text-muted">
                    {item.started_at && item.finished_at
                      ? duration(between(item.started_at, item.finished_at))
                      : ""}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
