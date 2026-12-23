import { useEffect, useState } from "react";

/** A piece of a line of code, with the class that colours it. */
export interface Token {
  text: string;
  className?: string;
}

const LANGUAGES: Record<string, string> = {
  py: "python",
  ts: "typescript",
  tsx: "typescript",
  js: "javascript",
  json: "json",
  css: "css",
  html: "xml",
  svg: "xml",
  md: "markdown",
  toml: "ini",
  ini: "ini",
  yml: "yaml",
  yaml: "yaml",
  sh: "bash",
  sql: "sql",
};

export function languageOf(path: string): string | null {
  if (path.endsWith("Makefile")) return "makefile";
  return LANGUAGES[path.split(".").at(-1) ?? ""] ?? null;
}

/** Lines of code split in coloured pieces. The colours arrive a moment later than the text. */
export function useHighlighted(code: string, language: string | null): Token[][] {
  const [ready, setReady] = useState<{ code: string; lines: Token[][] } | null>(null);
  useEffect(() => {
    if (!language) return;
    let current = true;
    void highlighter().then((highlight) => {
      if (current) setReady({ code, lines: linesOf(highlight(code, language)) });
    });
    return () => {
      current = false;
    };
  }, [code, language]);
  return ready?.code === code ? ready.lines : code.split("\n").map((text) => [{ text }]);
}

interface Node {
  type: string;
  value?: string;
  properties?: { className?: string[] };
  children?: Node[];
}

let loading: Promise<(code: string, language: string) => Node> | undefined;

/** The highlighter is only loaded by who opens a file. */
function highlighter() {
  loading ??= import("lowlight").then(({ common, createLowlight }) => {
    const lowlight = createLowlight(common);
    return (code, language) => lowlight.highlight(language, code) as Node;
  });
  return loading;
}

function linesOf(root: Node): Token[][] {
  const lines: Token[][] = [[]];
  const visit = (node: Node, className?: string) => {
    if (node.type === "text")
      (node.value ?? "").split("\n").forEach((text, index) => {
        if (index > 0) lines.push([]);
        if (text) lines.at(-1)?.push({ text, className });
      });
    const own = node.properties?.className?.join(" ") ?? className;
    for (const child of node.children ?? []) visit(child, own);
  };
  visit(root);
  return lines;
}
