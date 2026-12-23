import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleStop, ExternalLink, Play } from "lucide-react";

import { post, remove } from "../../api/client";
import type { ApplicationOut, PreviewOut } from "../../api/types";
import { Button, ButtonAnchor, Failure } from "../ui";

/** Start the delivered package inside the sandbox, to try it. */
export function PreviewControl({ application }: { application: ApplicationOut }) {
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["applications"] });
  const start = useMutation({
    mutationFn: () => post<PreviewOut>(`/applications/${application.id}/preview`),
    onSettled: refresh,
  });
  const stop = useMutation({
    mutationFn: () => remove(`/applications/${application.id}/preview`),
    onSettled: refresh,
  });
  if (application.preview_url)
    return (
      <>
        <ButtonAnchor look="primary" icon={ExternalLink} href={application.preview_url} newTab>
          Open it
        </ButtonAnchor>
        <Button icon={CircleStop} disabled={stop.isPending} onClick={() => stop.mutate()}>
          Stop it
        </Button>
      </>
    );
  return (
    <>
      <Button look="primary" icon={Play} disabled={start.isPending} onClick={() => start.mutate()}>
        {start.isPending ? "Starting" : "Try it"}
      </Button>
      {start.error && <Failure error={start.error} />}
    </>
  );
}
