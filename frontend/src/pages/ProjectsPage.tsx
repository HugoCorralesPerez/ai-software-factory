import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RotateCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";

import { post, remove } from "../api/client";
import { projects } from "../api/queries";
import type { ProjectOut, RunSummary } from "../api/types";
import { RunRow } from "../components/run/RunRow";
import { PageHeader } from "../components/shell/PageHeader";
import { Button, ButtonLink, Confirm, Empty, Failure, Loaded, Panel } from "../components/ui";
import { ago, plural } from "../lib/format";
import { isFinished } from "../lib/states";

export function ProjectsPage() {
  const list = useQuery(projects());
  return (
    <>
      <PageHeader
        title="Projects"
        actions={
          <ButtonLink to="/new" look="primary" icon={Plus}>
            New project
          </ButtonLink>
        }
      >
        A project is a specification. Each run builds it again from the beginning.
      </PageHeader>
      <Loaded from={list} lines={8}>
        {(items) =>
          items.length ? (
            <div className="flex flex-col gap-5">
              {items.map((item) => (
                <ProjectPanel key={item.id} project={item} />
              ))}
            </div>
          ) : (
            <Panel>
              <Empty
                title="There are no projects"
                action={<ButtonLink to="/new?demo">Start with the demonstration</ButtonLink>}
              >
                Write what an application has to do and the factory will build it.
              </Empty>
            </Panel>
          )
        }
      </Loaded>
    </>
  );
}

function ProjectPanel({ project }: { project: ProjectOut }) {
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const again = useRunAgain(project.id);
  const busy = project.runs.some((run) => !isFinished(run));
  return (
    <Panel
      title={project.name}
      note={
        <>
          {project.is_demo && "Demonstration · "}
          created {ago(project.created_at)}
        </>
      }
      actions={
        <>
          <Button
            look="quiet"
            icon={RotateCw}
            disabled={busy || again.isPending}
            onClick={() => again.mutate()}
          >
            Run again
          </Button>
          <Button
            look="quiet"
            icon={Trash2}
            disabled={busy}
            aria-label={`Delete ${project.name}`}
            onClick={() => setDeleting(true)}
          >
            Delete
          </Button>
        </>
      }
    >
      <p
        className={`max-w-[80ch] text-sm whitespace-pre-line text-muted ${open ? "" : "line-clamp-2"}`}
      >
        {project.specification}
      </p>
      <button
        type="button"
        className="link mt-1 cursor-pointer text-sm"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? "Show less" : "Read the specification"}
      </button>
      {again.error && (
        <div className="mt-4">
          <Failure error={again.error} />
        </div>
      )}
      {project.runs.length > 0 && (
        <ul className="-mx-3 mt-3 border-t border-edge pt-2">
          {project.runs.map((run) => (
            <RunRow key={run.id} run={run} named={false} />
          ))}
        </ul>
      )}
      {deleting && <DeleteProject project={project} onClose={() => setDeleting(false)} />}
    </Panel>
  );
}

function DeleteProject({ project, onClose }: { project: ProjectOut; onClose: () => void }) {
  const client = useQueryClient();
  const deletion = useMutation({
    mutationFn: () => remove(`/projects/${project.id}`),
    onSuccess: async () => {
      onClose();
      for (const name of ["projects", "runs", "dashboard", "applications", "testing", "agents"])
        void client.invalidateQueries({ queryKey: [name] });
    },
  });
  return (
    <Confirm
      title={`Delete ${project.name}`}
      action="Delete"
      busy={deletion.isPending}
      error={deletion.error}
      onConfirm={() => deletion.mutate()}
      onClose={onClose}
    >
      The specification, {plural(project.runs.length, "run")} with all their history, the generated
      code and the packaged applications will be deleted from this computer. This cannot be undone.
    </Confirm>
  );
}

/** Start another run of the same specification and go to see it. */
export function useRunAgain(projectId: string) {
  const client = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: () => post<RunSummary>(`/projects/${projectId}/runs`, {}),
    onSuccess: (run) => {
      for (const name of ["projects", "runs", "dashboard"])
        void client.invalidateQueries({ queryKey: [name] });
      void navigate(`/monitor/${run.id}`);
    },
  });
}
