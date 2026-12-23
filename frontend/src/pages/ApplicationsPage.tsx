import { useQuery } from "@tanstack/react-query";
import { Download, FolderOpen } from "lucide-react";
import { Link } from "react-router";

import { API } from "../api/client";
import { applications } from "../api/queries";
import type { ApplicationOut } from "../api/types";
import { PreviewControl } from "../components/results/PreviewControl";
import { picturesOf } from "../components/results/pictures";
import { PageHeader } from "../components/shell/PageHeader";
import { ButtonAnchor, ButtonLink, Empty, Loaded, Panel, Status } from "../components/ui";
import { ago, bytes, dateTime } from "../lib/format";
import type { Tone } from "../lib/states";

export const DELIVERY: Record<ApplicationOut["status"], { label: string; tone: Tone }> = {
  verified: { label: "Verified", tone: "ok" },
  partial: { label: "Delivered with failures", tone: "bad" },
};

export function ApplicationsPage() {
  const list = useQuery(applications());
  return (
    <>
      <PageHeader title="Applications">
        What the factory has delivered. Each package works on its own, without the factory.
      </PageHeader>
      <Loaded from={list} lines={8}>
        {(items) =>
          items.length ? (
            <ul className="flex flex-col gap-5">
              {items.map((item) => (
                <ApplicationRow key={item.id} application={item} />
              ))}
            </ul>
          ) : (
            <Panel>
              <Empty
                title="Nothing has been delivered yet"
                action={<ButtonLink to="/new">New project</ButtonLink>}
              >
                When a run ends, its application is packaged with its source code, documents, tests
                and reports, and it appears here.
              </Empty>
            </Panel>
          )
        }
      </Loaded>
    </>
  );
}

function ApplicationRow({ application }: { application: ApplicationOut }) {
  const [picture] = picturesOf(application);
  const passed = application.gates.filter((gate) => gate.passed).length;
  return (
    <li className="glass grid animate-rise gap-x-7 gap-y-5 p-5 md:grid-cols-[17rem_minmax(0,1fr)]">
      {picture ? (
        <Link
          to={`/applications/${application.id}`}
          tabIndex={-1}
          aria-hidden
          className="block overflow-hidden rounded-xl border border-edge"
        >
          <img
            src={picture.url}
            alt=""
            loading="lazy"
            className="aspect-[16/10] w-full object-cover object-top transition-transform duration-500 hover:scale-[1.03]"
          />
        </Link>
      ) : (
        <div className="hatched hidden aspect-[16/10] rounded-xl border border-edge md:block" />
      )}
      <div className="flex min-w-0 flex-col">
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h2 className="text-xl">
            <Link to={`/applications/${application.id}`} className="hover:text-hot">
              {application.name}
            </Link>
          </h2>
          <Status {...DELIVERY[application.status]} />
        </div>
        <p className="mt-2 max-w-[70ch] text-muted">{application.summary}</p>
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-faint">
          <span>Version {application.version}</span>
          <time dateTime={application.created_at} title={dateTime(application.created_at)}>
            {ago(application.created_at)}
          </time>
          <span>
            {passed} of {application.gates.length} conditions met
          </span>
          <span>{application.technologies.join(", ")}</span>
        </p>
        <div className="mt-auto flex flex-wrap gap-2 pt-5">
          <ButtonLink to={`/applications/${application.id}`} icon={FolderOpen}>
            Details
          </ButtonLink>
          <PreviewControl application={application} />
          <ButtonAnchor
            look="quiet"
            icon={Download}
            href={`${API}/applications/${application.id}/download`}
          >
            Download, {bytes(application.size_bytes)}
          </ButtonAnchor>
        </div>
      </div>
    </li>
  );
}
