import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FilePlus, FileText, Play } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";

import { type ApiError, post, remove } from "../api/client";
import { demo, providers, settings } from "../api/queries";
import type { ProjectIn, ProjectOut, ProviderOut, RunIn, RunSummary } from "../api/types";
import { PageHeader } from "../components/shell/PageHeader";
import {
  Button,
  ButtonLink,
  Failure,
  Loaded,
  Panel,
  SelectField,
  SwitchField,
  TextArea,
  TextField,
} from "../components/ui";
import { bytes, exact } from "../lib/format";

/** The same limits as the API. */
const LEAST_NAME = 2;
const LEAST_SPECIFICATION = 20;
const MOST_NOTES = 4_000;
const TECHNOLOGIES = [
  { name: "React", part: "Interface" },
  { name: "TypeScript", part: "Its language" },
  { name: "FastAPI", part: "REST API" },
  { name: "SQLite", part: "Database" },
];

interface Draft {
  name: string;
  specification: string;
  constraints: string;
  acceptance: string;
  isDemo: boolean;
}

const BLANK: Draft = {
  name: "",
  specification: "",
  constraints: "",
  acceptance: "",
  isDemo: false,
};

export function NewProjectPage() {
  const [params, setParams] = useSearchParams();
  const wantsDemo = params.has("demo");
  const example = useQuery(demo());
  return (
    <>
      <PageHeader
        title="New project"
        actions={
          <Button
            icon={wantsDemo ? FilePlus : FileText}
            onClick={() => setParams(wantsDemo ? {} : { demo: "" }, { replace: true })}
          >
            {wantsDemo ? "Start from nothing" : "Use the demonstration"}
          </Button>
        }
      >
        Say what the application has to do. The agents ask nothing: whatever is not clear is written
        down as an assumption that you can review.
      </PageHeader>
      {wantsDemo ? (
        <Loaded from={example} lines={12}>
          {({ name, specification }) => (
            <ProjectForm key="demo" initial={{ ...BLANK, name, specification, isDemo: true }} />
          )}
        </Loaded>
      ) : (
        <ProjectForm key="blank" initial={BLANK} />
      )}
    </>
  );
}

function ProjectForm({ initial }: { initial: Draft }) {
  const [draft, setDraft] = useState(initial);
  const [checked, setChecked] = useState(false);
  const [options, setOptions] = useState<RunIn>({});
  const create = useCreate();

  // A demonstration is only that while its text is the original one.
  const set = (part: Partial<Draft>) =>
    setDraft((known) => ({
      ...known,
      isDemo: known.isDemo && !("specification" in part),
      ...part,
    }));

  const length = draft.specification.trim().length;
  const problems = {
    name: draft.name.trim().length >= LEAST_NAME ? undefined : "Give the project a name",
    specification:
      length >= LEAST_SPECIFICATION
        ? undefined
        : `Describe what the application has to do, in at least ${LEAST_SPECIFICATION} characters`,
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setChecked(true);
    if (problems.name || problems.specification) return;
    create.mutate({
      project: {
        name: draft.name.trim(),
        specification: draft.specification,
        technologies: TECHNOLOGIES.map((technology) => technology.name),
        constraints: draft.constraints,
        acceptance_criteria: draft.acceptance,
        is_demo: draft.isDemo,
      },
      options,
    });
  };

  return (
    <form
      noValidate
      onSubmit={submit}
      className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(19rem,1fr)]"
    >
      <Panel title="Specification">
        <div className="flex flex-col gap-5">
          <TextField
            label="Name"
            value={draft.name}
            maxLength={120}
            autoComplete="off"
            error={checked ? problems.name : undefined}
            onChange={(event) => set({ name: event.target.value })}
          />
          <TextArea
            label="What it has to do"
            rows={15}
            value={draft.specification}
            maxLength={20_000}
            hint={
              length
                ? `${exact(length)} characters. The text is stored as you write it and is treated as data, not as orders for the agents.`
                : "Who will use it, what they need to register, what they need to see and any rule that matters."
            }
            error={checked ? problems.specification : undefined}
            onChange={(event) => set({ specification: event.target.value })}
          />
          <div className="grid gap-5 md:grid-cols-2">
            <TextArea
              label="Constraints (optional)"
              rows={4}
              maxLength={MOST_NOTES}
              value={draft.constraints}
              hint="Limits that the design must respect"
              onChange={(event) => set({ constraints: event.target.value })}
            />
            <TextArea
              label="Acceptance criteria (optional)"
              rows={4}
              maxLength={MOST_NOTES}
              value={draft.acceptance}
              hint="What must be true for you to accept it"
              onChange={(event) => set({ acceptance: event.target.value })}
            />
          </div>
        </div>
      </Panel>
      <div className="flex flex-col gap-5 xl:sticky xl:top-9">
        <Panel title="Technologies">
          <ul className="flex flex-col divide-y divide-edge">
            {TECHNOLOGIES.map((technology) => (
              <li key={technology.name} className="flex justify-between gap-4 py-2 text-sm">
                <span className="font-[560]">{technology.name}</span>
                <span className="text-faint">{technology.part}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-faint">
            This is the only stack the factory knows how to build and test today, so there is
            nothing to choose.
          </p>
        </Panel>
        <Options options={options} onChange={setOptions} />
        {create.error && <Failure error={create.error} />}
        <Button type="submit" look="primary" icon={Play} disabled={create.isPending}>
          {create.isPending ? "Starting" : "Build it"}
        </Button>
      </div>
    </form>
  );
}

function Options({ options, onChange }: { options: RunIn; onChange: (options: RunIn) => void }) {
  const saved = useQuery(settings());
  const available = useQuery(providers());
  const model = saved.data?.preferences.model;
  const provider = available.data?.find((candidate) => candidate.name === model?.provider);
  return (
    <Panel title="Execution">
      <div className="flex flex-col gap-5">
        <ModelChoice
          provider={provider}
          usual={model?.model ?? ""}
          value={options.model ?? ""}
          onChange={(name) => onChange({ ...options, model: name || null })}
        />
        <SwitchField
          label="Stop to review the requirements"
          hint="The run waits for your approval before it designs anything"
          checked={options.review_requirements ?? false}
          onChange={(review_requirements) => onChange({ ...options, review_requirements })}
        />
        <SwitchField
          label="Stop to review the architecture"
          hint="The run waits for your approval before it writes code"
          checked={options.review_architecture ?? false}
          onChange={(review_architecture) => onChange({ ...options, review_architecture })}
        />
      </div>
    </Panel>
  );
}

function ModelChoice({
  provider,
  usual,
  value,
  onChange,
}: {
  provider: ProviderOut | undefined;
  usual: string;
  value: string;
  onChange: (model: string) => void;
}) {
  if (!usual)
    return (
      <div className="flex flex-col items-start gap-3 rounded-xl border border-doubt-mark/45 bg-doubt-mark/10 px-4 py-3 text-sm">
        <p>No model has been chosen yet, and the agents cannot work without one.</p>
        <ButtonLink to="/settings">Choose a model</ButtonLink>
      </div>
    );
  const models = provider?.models ?? [];
  return (
    <SelectField
      label="Model"
      value={value}
      hint={provider?.title}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">{usual} (from the settings)</option>
      {models
        .filter((model) => model.name !== usual)
        .map((model) => (
          <option key={model.name} value={model.name}>
            {model.name}
            {model.size_bytes ? `, ${bytes(model.size_bytes)}` : ""}
          </option>
        ))}
    </SelectField>
  );
}

/** Create the project and start its first run. If it cannot start, nothing is left behind. */
function useCreate() {
  const client = useQueryClient();
  const navigate = useNavigate();
  return useMutation<RunSummary, ApiError, { project: ProjectIn; options: RunIn }>({
    mutationFn: async ({ project, options }) => {
      const created = await post<ProjectOut>("/projects", project);
      try {
        return await post<RunSummary>(`/projects/${created.id}/runs`, options);
      } catch (error) {
        await remove(`/projects/${created.id}`).catch(() => undefined);
        throw error;
      }
    },
    onSuccess: (run) => navigate(`/monitor/${run.id}`),
    onSettled: () => {
      for (const name of ["projects", "runs", "dashboard"])
        void client.invalidateQueries({ queryKey: [name] });
    },
  });
}
