import { useQuery } from "@tanstack/react-query";
import { ChevronRight, File, Folder as FolderIcon, Lock } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { changes, fileContent, files } from "../../api/queries";
import type { FileChangeOut, FileEntry, RunDetail } from "../../api/types";
import { ChangeDialog } from "../../components/code/ChangeDialog";
import { CodeView } from "../../components/code/CodeView";
import { Document } from "../../components/documents/Document";
import { Empty, Loaded, Panel } from "../../components/ui";
import { agentName } from "../../lib/agents";
import { bytes, dateTime, plural, sentence } from "../../lib/format";
import { type Folder, treeOf } from "../../lib/tree";

const ORIGINS: { key: string; label: string; explanation: string }[] = [
  { key: "agent", label: "Agents", explanation: "Written by a language model" },
  { key: "derived", label: "Derived", explanation: "Generated from the design, always the same" },
  { key: "template", label: "Template", explanation: "Common to every application" },
];

export function FilesTab({ run }: { run: RunDetail }) {
  const list = useQuery(files(run.id));
  const [params, setParams] = useSearchParams();
  const [origin, setOrigin] = useState<string>();
  const path = params.get("path");
  return (
    <Loaded from={list} lines={10}>
      {(entries) => {
        if (!entries.length)
          return (
            <Panel>
              <Empty title="There are no files yet">
                The project is prepared at the beginning of the development.
              </Empty>
            </Panel>
          );
        const found = entries.filter((entry) => !origin || entry.origin === origin);
        const chosen =
          entries.find((entry) => entry.path === path) ??
          entries.find((entry) => entry.path === "README.md") ??
          entries[0];
        return (
          <div className="grid items-start gap-5 lg:grid-cols-[19rem_minmax(0,1fr)]">
            <Panel title="Files" note={found.length} className="lg:sticky lg:top-6" flush>
              <div className="flex flex-wrap gap-1.5 px-5 pb-3">
                {ORIGINS.map((option) => (
                  <button
                    key={option.key}
                    type="button"
                    className="chip"
                    title={option.explanation}
                    aria-pressed={origin === option.key}
                    onClick={() => setOrigin(origin === option.key ? undefined : option.key)}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
              <div className="max-h-[38dvh] overflow-y-auto px-3 pb-3 lg:max-h-[70dvh]">
                <Tree
                  key={origin ?? "all"}
                  folder={treeOf(found)}
                  chosen={chosen?.path ?? ""}
                  open={origin !== undefined}
                  onChoose={(next) => setParams({ path: next }, { replace: true })}
                />
              </div>
            </Panel>
            {chosen && <FileView key={chosen.path} run={run} entry={chosen} />}
          </div>
        );
      }}
    </Loaded>
  );
}

interface TreeProps {
  folder: Folder<FileEntry>;
  chosen: string;
  open: boolean;
  onChoose: (path: string) => void;
}

function Tree({ folder, ...rest }: TreeProps) {
  return (
    <ul className="flex flex-col text-[0.8125rem]">
      {folder.folders.map((child) => (
        <Branch key={child.path} folder={child} {...rest} />
      ))}
      {folder.files.map(({ name, item }) => (
        <li key={item.path}>
          <button
            type="button"
            aria-current={item.path === rest.chosen ? "true" : undefined}
            onClick={() => rest.onChoose(item.path)}
            className={`flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1 text-left transition-colors hover:bg-edge ${item.path === rest.chosen ? "bg-edge text-text" : "text-muted"}`}
          >
            <File aria-hidden className="size-3.5 flex-none text-faint" />
            <span className="truncate font-mono text-xs">{name}</span>
            {item.protected && (
              <Lock aria-label="Protected" className="ml-auto size-3 flex-none text-faint" />
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}

function Branch({ folder, ...rest }: TreeProps) {
  const [open, setOpen] = useState(rest.open || rest.chosen.startsWith(`${folder.path}/`));
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1 text-left text-muted transition-colors hover:text-text"
      >
        <ChevronRight
          aria-hidden
          className={`size-3.5 flex-none transition-transform ${open ? "rotate-90" : ""}`}
        />
        <FolderIcon aria-hidden className="size-3.5 flex-none text-faint" />
        <span className="font-mono text-xs">{folder.name}</span>
      </button>
      {open && (
        <div className="ml-[0.9rem] border-l border-edge pl-1.5">
          <Tree folder={folder} {...rest} />
        </div>
      )}
    </li>
  );
}

function FileView({ run, entry }: { run: RunDetail; entry: FileEntry }) {
  const content = useQuery(fileContent(run.id, entry.path));
  const history = useQuery(changes(run.id));
  const mine = history.data?.filter((item) => item.path === entry.path) ?? [];
  const [diff, setDiff] = useState<FileChangeOut>();
  const [raw, setRaw] = useState(false);
  const origin = ORIGINS.find((option) => option.key === entry.origin);
  const readable = entry.path.endsWith(".md");
  return (
    <div className="flex min-w-0 flex-col gap-5">
      <Panel
        title={entry.path.split("/").at(-1)}
        note={
          <>
            {bytes(entry.size)}
            {origin && ` · ${origin.explanation.toLowerCase()}`}
            {entry.protected && " · agents cannot change it"}
          </>
        }
        actions={
          readable && (
            <button type="button" className="chip" aria-pressed={raw} onClick={() => setRaw(!raw)}>
              Source
            </button>
          )
        }
        flush
      >
        <Loaded from={content} lines={12}>
          {(file) =>
            file.path !== entry.path ? null : readable && !raw ? (
              <div className="px-5 pt-2 pb-5">
                <Document text={file.content} />
              </div>
            ) : (
              <>
                <div className="max-h-[70dvh] overflow-auto border-t border-edge">
                  <CodeView path={file.path} code={file.content} />
                </div>
                {file.truncated && (
                  <p className="px-5 py-3 text-sm text-faint">The file is longer than this.</p>
                )}
              </>
            )
          }
        </Loaded>
      </Panel>
      {mine.length > 0 && (
        <Panel title="History" note={plural(mine.length, "change")}>
          <ul className="flex flex-col divide-y divide-edge text-sm">
            {mine.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
                <button
                  type="button"
                  className="link cursor-pointer text-left"
                  onClick={() => setDiff(item)}
                >
                  {item.reason || sentence(item.action)}
                </button>
                <span className="text-faint">{agentName(item.agent)}</span>
                <span className="tabular ml-auto text-faint">
                  +{item.lines_added} −{item.lines_removed}
                </span>
                <time dateTime={item.created_at} className="text-faint">
                  {dateTime(item.created_at)}
                </time>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      {diff && <ChangeDialog change={diff} onClose={() => setDiff(undefined)} />}
    </div>
  );
}
