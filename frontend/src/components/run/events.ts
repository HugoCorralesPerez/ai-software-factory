import type { EventOut } from "../../api/types";

/** What somebody looks for in a log. */
export const TOPICS: { key: string; label: string; includes: (event: EventOut) => boolean }[] = [
  { key: "all", label: "Everything", includes: () => true },
  {
    key: "problems",
    label: "Problems",
    includes: (event) => event.level === "warning" || event.level === "error",
  },
  {
    key: "progress",
    label: "Phases and tasks",
    includes: (event) => ["phase", "task", "activity", "approval", "plan"].includes(event.kind),
  },
  {
    key: "files",
    label: "Files and documents",
    includes: (event) => ["files", "artifact", "documents", "design"].includes(event.kind),
  },
  {
    key: "quality",
    label: "Tests and audit",
    includes: (event) => ["tests", "fix", "criteria", "audit", "security"].includes(event.kind),
  },
];
