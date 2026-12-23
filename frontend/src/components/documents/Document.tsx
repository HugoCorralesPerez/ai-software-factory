import { Fragment, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const MERMAID = /^```mermaid\n[\s\S]*?^```$/gm;
const EXTERNAL = /^[a-z][a-z0-9+.-]*:/i;
/** With fewer titles than this, the document is short enough to do without an index. */
const LEAST_TITLES = 4;

interface DocumentProps {
  text: string;
  /** Its diagrams, in the order they appear in the text. */
  diagrams?: ReactNode[];
  /** Open the file of a relative link. Without it, or if it returns false, a link is only text. */
  onOpen?: (link: string) => boolean;
  /** Next to the text, an index with its titles. */
  index?: boolean;
}

/**
 * A document written by an agent. Its diagrams are Mermaid, so that they can be read on GitHub.
 * Here each one is drawn by the interface.
 */
export function Document({ text, diagrams = [], onOpen, index = false }: DocumentProps) {
  const parts = text.split(MERMAID);
  const titles = index ? titlesOf(parts) : [];
  const content = (
    <div className="prose min-w-0">
      {parts.map((part, number) => (
        <Fragment key={number}>
          {number > 0 && <div className="wide my-5">{diagrams[number - 1]}</div>}
          <Markdown remarkPlugins={[remarkGfm]} components={componentsOf(number, onOpen)}>
            {part}
          </Markdown>
        </Fragment>
      ))}
    </div>
  );
  if (titles.length < LEAST_TITLES) return content;
  return (
    <div className="grid gap-10 xl:grid-cols-[minmax(0,1fr)_12rem]">
      {content}
      <nav aria-label="In this document" className="hidden xl:block">
        <ol className="sticky top-6 flex max-h-[calc(100dvh-3rem)] flex-col gap-1.5 overflow-y-auto border-l border-edge py-1 pl-4 text-sm">
          {titles.map((title) => (
            <li key={title.id} className={title.level === 3 ? "pl-3" : ""}>
              <a
                href={`#${title.id}`}
                className="block truncate text-faint transition-colors hover:text-text"
                title={title.text}
              >
                {title.text}
              </a>
            </li>
          ))}
        </ol>
      </nav>
    </div>
  );
}

function componentsOf(part: number, onOpen: DocumentProps["onOpen"]): Components {
  return {
    h2: ({ node, children }) => (
      <h2 id={titleId(part, node?.position?.start.line ?? 0)}>{children}</h2>
    ),
    h3: ({ node, children }) => (
      <h3 id={titleId(part, node?.position?.start.line ?? 0)}>{children}</h3>
    ),
    table: ({ children }) => (
      <div className="table-scroll">
        <table>{children}</table>
      </div>
    ),
    a: ({ href = "", children }) => {
      if (EXTERNAL.test(href))
        return (
          <a href={href} target="_blank" rel="noreferrer">
            {children}
          </a>
        );
      if (!onOpen || href.startsWith("#")) return <>{children}</>;
      return (
        <button type="button" className="link cursor-pointer" onClick={() => onOpen(href)}>
          {children}
        </button>
      );
    },
    // The pictures of a document are files of the project. Here they have their own place.
    img: ({ alt }) => <span className="text-faint">{alt}</span>,
  };
}

interface Title {
  id: string;
  level: number;
  text: string;
}

/** The titles of each part, named by their line: two of them may say the same. */
export function titlesOf(parts: string[]): Title[] {
  return parts.flatMap((part, number) => {
    let code = false;
    return part.split("\n").flatMap((line, row) => {
      if (/^\s*(```|~~~)/.test(line)) code = !code;
      const [, marks = "", text = ""] = (!code && /^(#{2,3})\s+(.+)$/.exec(line)) || [];
      if (!marks) return [];
      return [
        { id: titleId(number, row + 1), level: marks.length, text: text.replace(/[`*]/g, "") },
      ];
    });
  });
}

function titleId(part: number, line: number): string {
  return `title-${part}-${line}`;
}
