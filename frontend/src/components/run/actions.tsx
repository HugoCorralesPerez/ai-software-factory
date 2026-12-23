import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleStop, Play } from "lucide-react";
import { useState } from "react";

import { post } from "../../api/client";
import type { RunSummary } from "../../api/types";
import { isMoving } from "../../lib/states";
import { Button, Confirm, Failure } from "../ui";

function useRunAction(runId: string, action: "cancel" | "resume") {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => post(`/runs/${runId}/${action}`),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["run", runId] });
      for (const name of ["dashboard", "projects", "runs"])
        void client.invalidateQueries({ queryKey: [name] });
    },
  });
}

/** Under the buttons of a header, in a line of its own. */
export function ActionFailure({ error }: { error: Error | null }) {
  if (!error) return null;
  return (
    <div className="order-last basis-full">
      <Failure error={error} />
    </div>
  );
}

/** Stop a run that moves, or continue one that stopped. */
export function RunControl({ run }: { run: RunSummary }) {
  const [asking, setAsking] = useState(false);
  const cancel = useRunAction(run.id, "cancel");
  const resume = useRunAction(run.id, "resume");
  const stoppable = isMoving(run) || run.activity === "waiting_approval";
  const resumable =
    run.activity === "interrupted" || run.state === "failed" || run.state === "cancelled";

  return (
    <>
      {stoppable && (
        <Button look="danger" icon={CircleStop} onClick={() => setAsking(true)}>
          Cancel
        </Button>
      )}
      {resumable && (
        <Button
          look="primary"
          icon={Play}
          disabled={resume.isPending}
          onClick={() => resume.mutate()}
        >
          Resume
        </Button>
      )}
      <ActionFailure error={resume.error} />
      {asking && (
        <Confirm
          title={`Cancel ${run.project_name}`}
          action="Cancel the run"
          busy={cancel.isPending}
          error={cancel.error}
          onConfirm={() => cancel.mutate(undefined, { onSuccess: () => setAsking(false) })}
          onClose={() => setAsking(false)}
        >
          The work stops as soon as the current step can be interrupted. Everything done until now
          is kept, and the run can be resumed later from the same phase.
        </Confirm>
      )}
    </>
  );
}
