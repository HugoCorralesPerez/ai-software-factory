import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, MessageSquareReply } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { post } from "../../api/client";
import type { DecisionIn, RunDetail } from "../../api/types";
import { Button, Failure, TextArea } from "../ui";

const SUBJECTS: Record<string, { title: string; tab: string; next: string }> = {
  requirements: {
    title: "The requirements are waiting for your review",
    tab: "requirements",
    next: "If you approve them, the architect starts with the design.",
  },
  architecture: {
    title: "The architecture is waiting for your review",
    tab: "architecture",
    next: "If you approve it, the plan is made and the development starts.",
  },
};

/** The run has stopped because somebody asked to be consulted. */
export function ApprovalPanel({ run, subject }: { run: RunDetail; subject: string }) {
  const [comment, setComment] = useState("");
  const client = useQueryClient();
  const decision = useMutation({
    mutationFn: (body: DecisionIn) => post(`/runs/${run.id}/decision`, body),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["run", run.id] });
      void client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
  const about = SUBJECTS[subject];
  return (
    <section
      aria-label="Review"
      className="animate-rise rounded-2xl border border-doubt-mark/50 bg-doubt-mark/10 p-5 sm:px-7"
    >
      <h2 className="text-lg">{about?.title ?? "The run is waiting for your review"}</h2>
      <p className="mt-1 text-sm text-muted">
        {about && (
          <>
            <Link to={`/runs/${run.id}/${about.tab}`} className="link">
              Read them here
            </Link>
            .{" "}
          </>
        )}
        {about?.next} If you ask for changes, the document is written again with your comments.
      </p>
      <div className="mt-4 max-w-3xl">
        <TextArea
          label="Comments"
          rows={3}
          maxLength={4000}
          value={comment}
          hint="Needed to ask for changes"
          onChange={(event) => setComment(event.target.value)}
        />
      </div>
      {decision.error && (
        <div className="mt-3">
          <Failure error={decision.error} />
        </div>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          look="primary"
          icon={Check}
          disabled={decision.isPending}
          onClick={() => decision.mutate({ approved: true, comment })}
        >
          Approve
        </Button>
        <Button
          icon={MessageSquareReply}
          disabled={decision.isPending || !comment.trim()}
          onClick={() => decision.mutate({ approved: false, comment })}
        >
          Ask for changes
        </Button>
      </div>
    </section>
  );
}
