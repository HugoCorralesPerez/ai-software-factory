import { useQuery } from "@tanstack/react-query";

import { change as changeQuery } from "../../api/queries";
import type { FileChangeOut } from "../../api/types";
import { agentName } from "../../lib/agents";
import { sentence } from "../../lib/format";
import { Dialog, Loaded } from "../ui";
import { DiffView } from "./CodeView";

/** One change of a file, line by line. */
export function ChangeDialog({ change, onClose }: { change: FileChangeOut; onClose: () => void }) {
  const detail = useQuery(changeQuery(change.id));
  return (
    <Dialog title={change.path} onClose={onClose} wide>
      <p className="mb-4 text-sm text-muted">
        {change.reason || sentence(change.action)}, by {agentName(change.agent)}
      </p>
      <Loaded from={detail}>{(item) => <DiffView diff={item.diff} />}</Loaded>
    </Dialog>
  );
}
