import type { GateOut } from "../../api/types";
import { Mark } from "../ui";

/** The conditions of a verified application. They are checked by the platform, not by a model. */
export function Gates({ gates }: { gates: GateOut[] }) {
  return (
    <ul className="flex flex-col divide-y divide-edge">
      {gates.map((gate) => (
        <li key={gate.key} className="flex gap-3 py-3 first:pt-1 last:pb-0">
          <span className="mt-0.5">
            <Mark tone={gate.passed ? "ok" : "bad"} size={16} />
          </span>
          <div className="min-w-0 text-sm">
            <p className="font-[540]">
              {gate.title}
              <span className="sr-only">: {gate.passed ? "yes" : "no"}</span>
            </p>
            <p className={gate.passed ? "text-faint" : "text-bad"}>{gate.detail}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}
