import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";

import { artifact, artifacts } from "../../api/queries";
import { agentName } from "../../lib/agents";
import { dataOf } from "../../lib/artifacts";
import { dateTime } from "../../lib/format";
import { Empty, Loaded, Panel } from "../ui";
import { Document } from "./Document";

interface ArtifactViewProps<T> {
  runId: string;
  kind: string;
  /** What to say while it does not exist. */
  pending: string;
  /** Another way to look at it, besides the document. */
  view?: (data: T) => ReactNode;
  diagrams?: (data: T) => ReactNode[];
}

/** A document of a run, in the version the reader chooses. */
export function ArtifactView<T>(props: ArtifactViewProps<T>) {
  const list = useQuery(artifacts(props.runId));
  return (
    <Loaded from={list}>
      {(items) => {
        const versions = items.filter((item) => item.kind === props.kind);
        if (!versions.length)
          return (
            <Panel>
              <Empty title="Not written yet">{props.pending}</Empty>
            </Panel>
          );
        const latest = Math.max(...versions.map((item) => item.version));
        return <Versions key={latest} {...props} latest={latest} />;
      }}
    </Loaded>
  );
}

function Versions<T>({
  runId,
  kind,
  view,
  diagrams,
  latest,
}: ArtifactViewProps<T> & { latest: number }) {
  const [version, setVersion] = useState(latest);
  const [asDocument, setAsDocument] = useState(!view);
  const content = useQuery(artifact(runId, kind, version));
  return (
    <Loaded from={content} lines={8}>
      {(item) => (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-faint">
            <span>
              By {agentName(item.agent)}, {dateTime(item.created_at)}
            </span>
            {latest > 1 && (
              <span className="flex items-center gap-1.5">
                {Array.from({ length: latest }, (_, i) => i + 1).map((number) => (
                  <button
                    key={number}
                    type="button"
                    className="chip"
                    aria-pressed={number === version}
                    onClick={() => setVersion(number)}
                  >
                    Version {number}
                  </button>
                ))}
              </span>
            )}
            {view && (
              <button
                type="button"
                className="chip ml-auto"
                aria-pressed={asDocument}
                onClick={() => setAsDocument(!asDocument)}
              >
                As a document
              </button>
            )}
          </div>
          {view && !asDocument ? (
            view(dataOf<T>(item))
          ) : (
            <Panel className="pt-5">
              <Document text={item.markdown} diagrams={diagrams?.(dataOf<T>(item))} index />
            </Panel>
          )}
        </div>
      )}
    </Loaded>
  );
}
