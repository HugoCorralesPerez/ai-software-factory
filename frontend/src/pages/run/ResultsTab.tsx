import { useQuery } from "@tanstack/react-query";
import { AppWindow } from "lucide-react";

import { artifact, artifacts, changes, findings, fixes } from "../../api/queries";
import type { GateOut, RunDetail } from "../../api/types";
import { type AuditCheck, Checks, Findings } from "../../components/results/Audit";
import { Corrections } from "../../components/results/Corrections";
import { Gates } from "../../components/results/Gates";
import { ButtonLink, Empty, Loaded, Panel } from "../../components/ui";
import { dataOf } from "../../lib/artifacts";

export function ResultsTab({ run }: { run: RunDetail }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-2">
      <div className="flex min-w-0 flex-col gap-5">
        <DeliveryPanel run={run} />
        <CorrectionsPanel runId={run.id} />
      </div>
      <AuditPanel runId={run.id} />
    </div>
  );
}

function DeliveryPanel({ run }: { run: RunDetail }) {
  const delivery = useArtifact<{ gates: GateOut[] }>(run.id, "delivery");
  return (
    <Panel
      title="Delivery"
      actions={
        run.application_id && (
          <ButtonLink to={`/applications/${run.application_id}`} icon={AppWindow}>
            Open the application
          </ButtonLink>
        )
      }
    >
      {delivery ? (
        <Gates gates={delivery.gates} />
      ) : (
        <Empty title="Nothing has been delivered yet">
          The release manager checks seven conditions before it calls an application verified. If
          any of them is not met, the application is delivered as partial.
        </Empty>
      )}
    </Panel>
  );
}

function CorrectionsPanel({ runId }: { runId: string }) {
  const attempts = useQuery(fixes(runId));
  const history = useQuery(changes(runId));
  return (
    <Panel title="Corrections" note={attempts.data?.length || undefined}>
      <Loaded from={attempts}>
        {(items) => <Corrections fixes={items} changes={history.data ?? []} />}
      </Loaded>
    </Panel>
  );
}

function AuditPanel({ runId }: { runId: string }) {
  const audit = useArtifact<{ checks: AuditCheck[] }>(runId, "audit");
  const found = useQuery(findings(runId));
  return (
    <div className="flex min-w-0 flex-col gap-5">
      <Panel title="Audit" note={audit && `${audit.checks.length} checks`}>
        {audit ? (
          <Checks checks={audit.checks} />
        ) : (
          <Empty title="Not audited yet">
            The code reviewer and the security auditor work when the tests have finished.
          </Empty>
        )}
      </Panel>
      {audit && (
        <Panel title="Findings">
          <Loaded from={found}>
            {(items) =>
              items.length ? (
                <Findings findings={items} runId={runId} />
              ) : (
                <p className="text-sm text-muted">
                  The reviewers found nothing. That does not mean there is nothing to find.
                </p>
              )
            }
          </Loaded>
        </Panel>
      )}
    </div>
  );
}

function useArtifact<T>(runId: string, kind: string): T | undefined {
  const list = useQuery(artifacts(runId));
  const exists = list.data?.some((item) => item.kind === kind) ?? false;
  const content = useQuery({ ...artifact(runId, kind), enabled: exists });
  return content.data && dataOf<T>(content.data);
}
