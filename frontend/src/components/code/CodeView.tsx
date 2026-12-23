import { languageOf, useHighlighted } from "../../lib/highlight";
import { Scroller } from "../ui";

/** The content of a file. It is text written by a model, so it is never interpreted as HTML. */
export function CodeView({ path, code }: { path: string; code: string }) {
  const lines = useHighlighted(code.replace(/\n$/, ""), languageOf(path));
  return (
    <Scroller label={path} className="code py-3">
      <table className="border-separate border-spacing-0">
        <tbody>
          {lines.map((tokens, index) => (
            <tr key={index}>
              <td className="sticky left-0 bg-surface pr-4 pl-4 text-right text-faint/70 select-none">
                {index + 1}
              </td>
              <td className="pr-6 whitespace-pre">
                {tokens.map((token, i) => (
                  <span key={i} className={token.className}>
                    {token.text}
                  </span>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Scroller>
  );
}

const LINE: Record<string, string> = {
  "+": "bg-ok-mark/12 text-ok",
  "-": "bg-bad-mark/12 text-bad",
  "@": "text-faint",
};

/** What changed in a file, as `diff` tells it. */
export function DiffView({ diff }: { diff: string }) {
  if (!diff.trim()) return <p className="text-sm text-muted">The content did not change.</p>;
  const lines = diff.split("\n").filter((line) => !/^(---|\+\+\+) /.test(line));
  return (
    <Scroller label="Changes" className="code rounded-xl border border-edge bg-floor/60 py-2">
      <div className="w-max min-w-full">
        {lines.map((line, index) => (
          <div key={index} className={`px-4 whitespace-pre ${LINE[line.charAt(0)] ?? ""}`}>
            {line || " "}
          </div>
        ))}
      </div>
    </Scroller>
  );
}

/** Raw output of a program or of a model. */
export function Output({ label, text }: { label: string; text: string }) {
  if (!text.trim()) return null;
  return (
    <div>
      <h3 className="mb-2 text-sm text-muted">{label}</h3>
      <Scroller
        label={label}
        className="max-h-[26rem] rounded-xl border border-edge bg-floor/60 px-4 py-3"
      >
        <pre className="code whitespace-pre-wrap [overflow-wrap:anywhere]">{text}</pre>
      </Scroller>
    </div>
  );
}
