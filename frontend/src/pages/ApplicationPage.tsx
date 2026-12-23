import { useQuery } from "@tanstack/react-query";
import { Download, FolderOpen } from "lucide-react";
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { API } from "../api/client";
import { application as applicationQuery, fileContent } from "../api/queries";
import type { ApplicationOut } from "../api/types";
import { CodeView } from "../components/code/CodeView";
import { Document } from "../components/documents/Document";
import { Gates } from "../components/results/Gates";
import { picturesOf } from "../components/results/pictures";
import { PreviewControl } from "../components/results/PreviewControl";
import { PageHeader } from "../components/shell/PageHeader";
import {
  ButtonAnchor,
  ButtonLink,
  Dialog,
  Failure,
  Loaded,
  Loading,
  Panel,
  Status,
} from "../components/ui";
import { bytes, dateTime } from "../lib/format";
import { DELIVERY } from "./ApplicationsPage";

export function ApplicationPage() {
  const { applicationId = "" } = useParams();
  const detail = useQuery(applicationQuery(applicationId));
  if (detail.isError) return <Failure error={detail.error} onRetry={() => void detail.refetch()} />;
  if (!detail.data) return <Loading lines={12} />;
  return <Delivered application={detail.data} />;
}

function Delivered({ application }: { application: ApplicationOut }) {
  return (
    <>
      <PageHeader
        title={application.name}
        above={
          <Link to="/applications" className="link">
            Applications
          </Link>
        }
        actions={
          <>
            <PreviewControl application={application} />
            <ButtonAnchor icon={Download} href={`${API}/applications/${application.id}/download`}>
              Download, {bytes(application.size_bytes)}
            </ButtonAnchor>
            <ButtonLink to={`/runs/${application.run_id}`} icon={FolderOpen}>
              Its run
            </ButtonLink>
          </>
        }
      >
        <p className="max-w-[70ch]">{application.summary}</p>
        <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          <Status {...DELIVERY[application.status]} />
          <span>Version {application.version}</span>
          <span>{dateTime(application.created_at)}</span>
          <span>{application.technologies.join(", ")}</span>
        </p>
      </PageHeader>
      <div className="flex flex-col gap-5">
        <Pictures application={application} />
        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
          <div className="flex min-w-0 flex-col gap-5">
            <Panel title="Conditions of a verified application">
              <Gates gates={application.gates} />
            </Panel>
            <Panel title="Package">
              <p className="text-sm text-muted">
                Source code, documents, tests, reports and the interface already built. Follow its
                README to start it on another computer.
              </p>
              <p className="mt-3 text-sm text-faint">SHA-256</p>
              <p className="font-mono text-xs [overflow-wrap:anywhere]">{application.sha256}</p>
            </Panel>
          </div>
          <Documents application={application} />
        </div>
      </div>
    </>
  );
}

function Pictures({ application }: { application: ApplicationOut }) {
  const pictures = picturesOf(application);
  const [open, setOpen] = useState<string>();
  const shown = pictures.find((picture) => picture.path === open);
  if (!pictures.length) return null;
  return (
    <Panel title="Screenshots" note="taken by the browser tests while they used it">
      <ul className="flex snap-x gap-4 overflow-x-auto pb-2">
        {pictures.map((picture) => (
          <li key={picture.path} className="w-[min(82vw,25rem)] flex-none snap-start">
            <button
              type="button"
              className="block w-full cursor-zoom-in overflow-hidden rounded-xl border border-edge transition-colors hover:border-edge-strong"
              onClick={() => setOpen(picture.path)}
            >
              <img
                src={picture.url}
                alt={`${picture.title} page of ${application.name}`}
                loading="lazy"
                className="aspect-[16/10] w-full object-cover object-top"
              />
            </button>
            <p className="mt-2 text-sm text-muted">{picture.title}</p>
          </li>
        ))}
      </ul>
      {shown && (
        <Dialog title={shown.title} onClose={() => setOpen(undefined)} wide>
          <img
            src={shown.url}
            alt={`${shown.title} page of ${application.name}`}
            className="w-full rounded-lg border border-edge"
          />
        </Dialog>
      )}
    </Panel>
  );
}

const FIRST = "README.md";

function Documents({ application }: { application: ApplicationOut }) {
  const [params, setParams] = useSearchParams();
  const readable = application.documents.filter((path) => !path.endsWith(".png"));
  const wanted = params.get("document") ?? FIRST;
  const path = readable.includes(wanted) ? wanted : (readable[0] ?? FIRST);
  const content = useQuery(fileContent(application.run_id, path));
  return (
    <Panel title="Documents" note={readable.length} flush>
      <div className="flex flex-wrap gap-1.5 px-5 pb-3">
        {readable.map((item) => (
          <button
            key={item}
            type="button"
            className="chip"
            title={item}
            aria-pressed={item === path}
            onClick={() => setParams({ document: item }, { replace: true })}
          >
            {item.split("/").at(-1)}
          </button>
        ))}
      </div>
      <div className="max-h-[75dvh] overflow-y-auto border-t border-edge">
        <Loaded from={content} lines={12}>
          {(file) =>
            file.path.endsWith(".md") ? (
              <div className="px-5 py-5">
                <Document
                  text={file.content}
                  onOpen={(link) => {
                    const next = follow(file.path, link);
                    if (!readable.includes(next)) return false;
                    setParams({ document: next }, { replace: true });
                    return true;
                  }}
                />
              </div>
            ) : (
              <CodeView path={file.path} code={file.content} />
            )
          }
        </Loaded>
      </div>
    </Panel>
  );
}

/** The file that a relative link of a document points to. */
function follow(from: string, link: string): string {
  const parts = from.split("/").slice(0, -1);
  for (const part of (link.split("#")[0] ?? "").split("/")) {
    if (part === "..") parts.pop();
    else if (part && part !== ".") parts.push(part);
  }
  return parts.join("/");
}
