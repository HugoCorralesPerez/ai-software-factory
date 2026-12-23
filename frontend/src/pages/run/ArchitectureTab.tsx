import type { Blueprint, RunDetail } from "../../api/types";
import { ArtifactView } from "../../components/documents/ArtifactView";
import { ComponentDiagram, DataModelDiagram } from "../../components/documents/diagrams";

export function ArchitectureTab({ run }: { run: RunDetail }) {
  return (
    <ArtifactView<Blueprint>
      runId={run.id}
      kind="architecture"
      pending="The software architect designs the application once the requirements are ready."
      diagrams={(blueprint) => [
        <ComponentDiagram key="components" blueprint={blueprint} />,
        <DataModelDiagram key="data" blueprint={blueprint} />,
      ]}
    />
  );
}
