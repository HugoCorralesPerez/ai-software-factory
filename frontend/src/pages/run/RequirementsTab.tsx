import { useQuery } from "@tanstack/react-query";

import { artifact, artifacts } from "../../api/queries";
import type {
  AcceptanceCriterion,
  CriterionResult,
  RequirementsSpec,
  RunDetail,
  Verdict,
} from "../../api/types";
import { ArtifactView } from "../../components/documents/ArtifactView";
import { Mark, Panel } from "../../components/ui";
import { dataOf } from "../../lib/artifacts";
import { sentence } from "../../lib/format";
import { PRIORITY, type Tone } from "../../lib/states";

export const VERDICT: Record<Verdict, { label: string; tone: Tone }> = {
  verified: { label: "Verified by a test", tone: "ok" },
  failed: { label: "Failed", tone: "bad" },
  unverified: { label: "Unverified", tone: "doubt" },
};

export function RequirementsTab({ run }: { run: RunDetail }) {
  const results = useCriteria(run.id);
  return (
    <ArtifactView<RequirementsSpec>
      runId={run.id}
      kind="requirements"
      pending="The product analyst writes them at the beginning of the run."
      view={(spec) => <Requirements spec={spec} results={results} />}
    />
  );
}

/** What the tests say about each criterion, if they have run. */
export function useCriteria(runId: string): CriterionResult[] {
  const list = useQuery(artifacts(runId));
  const reported = list.data?.some((item) => item.kind === "test_report") ?? false;
  const report = useQuery({ ...artifact(runId, "test_report"), enabled: reported });
  return report.data ? dataOf<{ criteria: CriterionResult[] }>(report.data).criteria : [];
}

function Requirements({ spec, results }: { spec: RequirementsSpec; results: CriterionResult[] }) {
  const verdicts = new Map(results.map((result) => [result.criterion, result]));
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div className="flex min-w-0 flex-col gap-5">
        <Panel title={spec.product_name}>
          <div className="flex max-w-[78ch] flex-col gap-3 text-[#cfdbde]">
            <p>{spec.summary}</p>
            <p>{spec.problem}</p>
          </div>
          {spec.target_users.length > 0 && (
            <p className="mt-3 text-sm text-faint">For {spec.target_users.join(", ")}</p>
          )}
        </Panel>
        <Panel title="What it has to do" note={spec.functional.length}>
          <ol className="flex flex-col divide-y divide-edge">
            {spec.functional.map((item) => (
              <li key={item.id} className="py-4 first:pt-1 last:pb-0">
                <div className="flex items-baseline gap-3">
                  <span className="font-mono text-xs text-faint">{item.id}</span>
                  <h3 className="flex-1 text-[0.9375rem]">{item.title}</h3>
                  <span className="text-sm text-faint">{PRIORITY[item.priority]}</span>
                </div>
                <p className="mt-1 max-w-[78ch] text-sm text-muted">{item.description}</p>
                <ul className="mt-3 flex flex-col gap-2">
                  {spec.acceptance_criteria
                    .filter((criterion) => criterion.requirement_id === item.id)
                    .map((criterion) => (
                      <Criterion
                        key={criterion.id}
                        criterion={criterion}
                        result={verdicts.get(criterion.id)}
                      />
                    ))}
                </ul>
              </li>
            ))}
          </ol>
        </Panel>
      </div>
      <div className="flex min-w-0 flex-col gap-5">
        <Panel title="Not clear in the specification" note={spec.ambiguities.length}>
          {spec.ambiguities.length ? (
            <ul className="flex flex-col gap-4 text-sm">
              {spec.ambiguities.map((item) => (
                <li key={item.question}>
                  <p className="font-[540]">{item.question}</p>
                  <p className="mt-0.5 text-muted">{item.assumption}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">The analyst found nothing ambiguous.</p>
          )}
        </Panel>
        <Panel title="Quality" note={spec.non_functional.length}>
          <ul className="flex flex-col gap-3 text-sm">
            {spec.non_functional.map((item) => (
              <li key={item.id}>
                <span className="text-faint">{sentence(item.category)}. </span>
                {item.description}
              </li>
            ))}
          </ul>
        </Panel>
        {spec.edge_cases.length > 0 && (
          <Panel title="Special cases" note={spec.edge_cases.length}>
            <ul className="flex flex-col gap-3 text-sm">
              {spec.edge_cases.map((item) => (
                <li key={item.situation}>
                  <p className="font-[540]">{item.situation}</p>
                  <p className="mt-0.5 text-muted">{item.expected_behavior}</p>
                </li>
              ))}
            </ul>
          </Panel>
        )}
        {spec.out_of_scope.length > 0 && (
          <Panel title="Out of scope">
            <ul className="list-disc pl-4 text-sm text-muted">
              {spec.out_of_scope.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </Panel>
        )}
      </div>
    </div>
  );
}

function Criterion({
  criterion,
  result,
}: {
  criterion: AcceptanceCriterion;
  result: CriterionResult | undefined;
}) {
  const verdict = result && VERDICT[result.verdict];
  return (
    <li className="flex gap-2.5 text-sm">
      <span className="mt-1" title={verdict?.label ?? "No tests yet"}>
        <Mark tone={verdict?.tone ?? "idle"} size={13} />
      </span>
      <span className="min-w-0">
        <span className="font-mono text-xs text-faint">{criterion.id}</span>{" "}
        <span className="text-faint">Given</span> {criterion.given},{" "}
        <span className="text-faint">when</span> {criterion.when},{" "}
        <span className="text-faint">then</span> {criterion.then}
        <span className="sr-only">. {verdict?.label ?? "No tests yet"}</span>
        {result && result.verdict !== "verified" && result.reason && (
          <span className="mt-0.5 block text-faint">{result.reason}</span>
        )}
      </span>
    </li>
  );
}
