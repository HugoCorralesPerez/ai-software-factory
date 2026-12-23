import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";

import { put } from "../api/client";
import { providers, settings, system } from "../api/queries";
import type {
  EnvironmentVariable,
  Limits,
  ModelPreferences,
  Permissions,
  Preferences,
  ProviderOut,
  SettingsOut,
  SystemOut,
} from "../api/types";
import { PageHeader } from "../components/shell/PageHeader";
import {
  Button,
  Failure,
  Loaded,
  Panel,
  SelectField,
  Status,
  SwitchField,
  TextField,
} from "../components/ui";
import { bytes, exact } from "../lib/format";
import { providerName } from "../lib/states";

export function SettingsPage() {
  const current = useQuery(settings());
  const machine = useQuery(system());
  return (
    <>
      <PageHeader title="Settings">
        They apply to the runs that start from now on. A run keeps the rules it started with.
      </PageHeader>
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <Loaded from={current} lines={12}>
            {(data) => <PreferencesForm key={JSON.stringify(data.preferences)} initial={data} />}
          </Loaded>
        </div>
        <Loaded from={machine} lines={12}>
          {(data) => (
            <div className="flex min-w-0 flex-col gap-5">
              <Machine system={data} />
              <Isolation system={data} />
            </div>
          )}
        </Loaded>
      </div>
      {current.data && <Environment variables={current.data.environment} />}
    </>
  );
}

type Errors = Partial<Record<keyof Limits | "model" | "temperature" | "context_window", string>>;

function PreferencesForm({ initial }: { initial: SettingsOut }) {
  const client = useQueryClient();
  const [draft, setDraft] = useState<Preferences>(initial.preferences);
  const [errors, setErrors] = useState<Errors>({});
  const save = useMutation({
    mutationFn: (preferences: Preferences) => put<SettingsOut>("/settings", preferences),
    onSuccess: (saved) => {
      client.setQueryData(settings().queryKey, saved);
      for (const name of ["system", "providers"])
        void client.invalidateQueries({ queryKey: [name] });
    },
  });
  const changed = JSON.stringify(draft) !== JSON.stringify(initial.preferences);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const found = check(draft);
    setErrors(found);
    if (!Object.keys(found).length) save.mutate(draft);
  };

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-5">
      <ModelPanel
        value={draft.model}
        allowed={draft.permissions.external_providers}
        errors={errors}
        onChange={(part) => setDraft({ ...draft, model: { ...draft.model, ...part } })}
      />
      <PermissionsPanel
        value={draft.permissions}
        onChange={(part) => setDraft({ ...draft, permissions: { ...draft.permissions, ...part } })}
      />
      <LimitsPanel
        value={draft.limits}
        errors={errors}
        onChange={(part) => setDraft({ ...draft, limits: { ...draft.limits, ...part } })}
      />
      {save.error && <Failure error={save.error} />}
      <div className="glass sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <p className="text-sm text-muted" aria-live="polite">
          {changed ? "There are changes that have not been saved" : "Everything is saved"}
        </p>
        <div className="flex gap-2">
          {changed && (
            <Button
              look="quiet"
              onClick={() => {
                setDraft(initial.preferences);
                setErrors({});
              }}
            >
              Discard
            </Button>
          )}
          <Button type="submit" look="primary" icon={Save} disabled={!changed || save.isPending}>
            Save
          </Button>
        </div>
      </div>
    </form>
  );
}

/** Not a possible name of a model. */
const OTHER = " ";

function ModelPanel({
  value,
  allowed,
  errors,
  onChange,
}: {
  value: ModelPreferences;
  allowed: boolean;
  errors: Errors;
  onChange: (part: Partial<ModelPreferences>) => void;
}) {
  const list = useQuery(providers());
  const provider = list.data?.find((item) => item.name === value.provider);
  // Asking each provider for its models takes a moment. Until then there is only what was saved.
  const models = list.isPending
    ? [{ name: value.model, size_bytes: null, detail: "" }]
    : (provider?.models ?? []);
  const chosen = models.find((model) => model.name === value.model);
  const [writing, setWriting] = useState(false);
  const another = !models.length || writing || (value.model !== "" && !chosen);
  return (
    <Panel title="Model">
      <div className="grid gap-5 sm:grid-cols-2">
        <SelectField
          label="Provider"
          value={value.provider}
          hint={provider && describeProvider(provider, allowed)}
          onChange={(event) => {
            const name = event.target.value as ModelPreferences["provider"];
            const first = list.data?.find((item) => item.name === name)?.models[0]?.name;
            onChange({ provider: name, model: first ?? "" });
          }}
        >
          {list.data ? (
            list.data.map((item) => (
              <option key={item.name} value={item.name}>
                {item.title}
              </option>
            ))
          ) : (
            <option value={value.provider}>{providerName(value.provider)}</option>
          )}
        </SelectField>
        <div className="flex flex-col gap-3">
          {models.length > 0 && (
            <SelectField
              label="Model"
              value={another ? OTHER : value.model}
              hint={
                chosen &&
                [chosen.detail, chosen.size_bytes && bytes(chosen.size_bytes)]
                  .filter(Boolean)
                  .join(", ")
              }
              onChange={(event) => {
                const name = event.target.value;
                setWriting(name === OTHER);
                onChange({ model: name.trim() });
              }}
            >
              {!value.model && <option value="">Choose one</option>}
              {models.map((model) => (
                <option key={model.name} value={model.name}>
                  {model.name}
                </option>
              ))}
              <option value={OTHER}>Another one</option>
            </SelectField>
          )}
          {another && (
            <TextField
              label={models.length ? "Name of the model" : "Model"}
              value={value.model}
              error={errors.model}
              hint="As its provider calls it"
              onChange={(event) => onChange({ model: event.target.value })}
            />
          )}
        </div>
        <NumberField
          label="Temperature"
          step={0.1}
          value={value.temperature}
          error={errors.temperature}
          hint="Low values give more predictable code"
          onChange={(temperature) => onChange({ temperature })}
        />
        <NumberField
          label="Context window"
          step={1024}
          value={value.context_window}
          error={errors.context_window}
          hint="Tokens. A bigger one needs more memory"
          onChange={(context_window) => onChange({ context_window })}
        />
      </div>
      <div className="mt-5">
        <SwitchField
          label="Let the model reason before it answers"
          hint="Better decisions with some models, but several times slower"
          checked={value.reasoning}
          onChange={(reasoning) => onChange({ reasoning })}
        />
      </div>
    </Panel>
  );
}

function describeProvider(provider: ProviderOut, allowed: boolean): string {
  if (!provider.external) return provider.detail;
  return allowed
    ? provider.detail
    : "External: your specification and the code would leave this computer. Allow it below to use it.";
}

function PermissionsPanel({
  value,
  onChange,
}: {
  value: Permissions;
  onChange: (part: Partial<Permissions>) => void;
}) {
  return (
    <Panel title="Permissions">
      <div className="flex flex-col gap-5">
        <SwitchField
          label="Use external providers"
          hint="Sends the specification and the generated code to the service you choose, which may charge for it. Without this permission nothing leaves this computer."
          checked={value.external_providers}
          onChange={(external_providers) => onChange({ external_providers })}
        />
        <SwitchField
          label="Continue interrupted runs when the factory starts"
          hint="If the computer or the server stops in the middle of a run, it goes on by itself from the last completed step"
          checked={value.resume_on_start}
          onChange={(resume_on_start) => onChange({ resume_on_start })}
        />
        <p className="text-sm text-muted">
          What no setting allows: agents cannot publish code, deploy anything, install packages, use
          the network or read files outside their project.
        </p>
      </div>
    </Panel>
  );
}

/** The bounds are the ones of the API, which checks them again. */
const LIMITS: Record<keyof Limits, { label: string; hint: string; from: number; to: number }> = {
  run_minutes: { label: "Minutes per run", hint: "Of work, without the waits", from: 10, to: 1440 },
  model_calls: { label: "Answers per run", hint: "Questions to the model", from: 20, to: 5000 },
  tokens: { label: "Tokens per run", hint: "Read and written", from: 50_000, to: 100_000_000 },
  attempts_per_answer: {
    label: "Attempts per answer",
    hint: "When the checks reject an answer",
    from: 1,
    to: 10,
  },
  attempts_per_task: { label: "Attempts per task", hint: "Before it fails", from: 1, to: 5 },
  fix_iterations: {
    label: "Correction rounds",
    hint: "After the tests. Zero turns them off",
    from: 0,
    to: 20,
  },
  attempts_per_failure: {
    label: "Attempts per failure",
    hint: "For the same problem",
    from: 1,
    to: 10,
  },
  parallel_tasks: {
    label: "Tasks at the same time",
    hint: "More than one only helps with fast models",
    from: 1,
    to: 8,
  },
  sandbox_seconds: {
    label: "Seconds per execution",
    hint: "Of each program in the sandbox",
    from: 10,
    to: 1800,
  },
  sandbox_memory_mb: {
    label: "Memory per execution",
    hint: "In megabytes",
    from: 512,
    to: 16_384,
  },
};

function LimitsPanel({
  value,
  errors,
  onChange,
}: {
  value: Limits;
  errors: Errors;
  onChange: (part: Partial<Limits>) => void;
}) {
  return (
    <Panel title="Limits" note="whatever happens, a run ends">
      <div className="grid gap-x-5 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
        {(Object.keys(LIMITS) as (keyof Limits)[]).map((name) => (
          <NumberField
            key={name}
            label={LIMITS[name].label}
            hint={LIMITS[name].hint}
            value={value[name]}
            error={errors[name]}
            onChange={(next) => onChange({ [name]: next })}
          />
        ))}
      </div>
    </Panel>
  );
}

/** Keeps what is written while it is not a number yet. */
function NumberField({
  value,
  onChange,
  step = 1,
  ...rest
}: {
  label: string;
  hint: string;
  value: number;
  step?: number;
  error?: string;
  onChange: (value: number) => void;
}) {
  const [text, setText] = useState(String(value));
  return (
    <TextField
      type="number"
      inputMode="decimal"
      step={step}
      value={text}
      onChange={(event) => {
        setText(event.target.value);
        onChange(event.target.value.trim() === "" ? Number.NaN : Number(event.target.value));
      }}
      {...rest}
    />
  );
}

function check({ model, limits }: Preferences): Errors {
  const errors: Errors = {};
  if (!(model.temperature >= 0 && model.temperature <= 1.5))
    errors.temperature = "Between 0 and 1.5";
  if (!(model.context_window >= 8_192 && model.context_window <= 262_144))
    errors.context_window = "Between 8,192 and 262,144";
  for (const name of Object.keys(LIMITS) as (keyof Limits)[]) {
    const { from, to } = LIMITS[name];
    const value = limits[name];
    if (!(Number.isInteger(value) && value >= from && value <= to))
      errors[name] = `Between ${exact(from)} and ${exact(to)}`;
  }
  return errors;
}

function Machine({ system: data }: { system: SystemOut }) {
  return (
    <Panel title="This computer" note={`version ${data.version}`}>
      <ul className="flex flex-col gap-4">
        {data.components.map((component) => (
          <li key={component.key}>
            <Status tone={component.ready ? "ok" : "bad"} label={component.name} />
            <p className="mt-0.5 pl-[1.375rem] text-sm text-faint [overflow-wrap:anywhere]">
              {component.detail}
            </p>
          </li>
        ))}
      </ul>
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 border-t border-edge pt-4 text-sm">
        <Fact term="System">
          {data.operating_system}, {data.machine}
        </Fact>
        <Fact term="Processors">{data.processors}</Fact>
        <Fact term="Memory">{data.memory_gb} GB</Fact>
        <Fact term="Free disk">{data.free_disk_gb} GB</Fact>
        <div className="col-span-2">
          <dt className="text-faint">Folder of the factory, {data.used_mb} MB used</dt>
          <dd className="font-mono text-xs leading-6 [overflow-wrap:anywhere]">{data.home}</dd>
        </div>
      </dl>
    </Panel>
  );
}

function Fact({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-faint">{term}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function Isolation({ system: { isolation } }: { system: SystemOut }) {
  return (
    <Panel title="Isolation of generated code" note={isolation?.backend}>
      {isolation ? (
        <div className="flex flex-col gap-4 text-sm">
          <dl className="flex flex-col gap-4">
            <Fact term="Files">{isolation.filesystem}</Fact>
            <Fact term="Network">{isolation.network}</Fact>
            <Fact term="Resources">{isolation.resources}</Fact>
          </dl>
          <div className="border-t border-edge pt-4">
            <h3 className="mb-1.5 text-sm font-normal text-faint">What it does not guarantee</h3>
            <ul className="flex list-disc flex-col gap-1.5 pl-4">
              {isolation.limitations.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
      ) : (
        <p className="text-sm text-bad">
          This system has no isolation that the factory can use, so it refuses to execute generated
          code.
        </p>
      )}
    </Panel>
  );
}

function Environment({ variables }: { variables: EnvironmentVariable[] }) {
  return (
    <Panel
      title="Environment variables"
      note="read from the environment or from the .env file when the server starts"
      className="mt-5"
      flush
    >
      <div className="sideways px-2">
        <table className="data-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>What it is</th>
              <th>Value</th>
            </tr>
          </thead>
          <tbody>
            {variables.map((variable) => (
              <tr key={variable.name}>
                <td className="font-mono text-xs">{variable.name}</td>
                <td className="text-muted">{variable.description}</td>
                <td className="font-mono text-xs [overflow-wrap:anywhere]">
                  {variable.secret ? (
                    <span className="font-sans text-sm text-muted">
                      {variable.is_set ? "Set. It is never shown" : "Not set"}
                    </span>
                  ) : (
                    variable.value || <span className="font-sans text-sm text-muted">Not set</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
