import {
  BookOpenText,
  ClipboardList,
  Cog,
  DraftingCompass,
  FlaskConical,
  ListTree,
  type LucideIcon,
  PackageCheck,
  PanelsTopLeft,
  ScanSearch,
  Server,
  ShieldCheck,
} from "lucide-react";

import type { AgentRole } from "../../api/types";

const ICONS: Record<AgentRole, LucideIcon> = {
  product_analyst: ClipboardList,
  architect: DraftingCompass,
  planner: ListTree,
  backend_developer: Server,
  frontend_developer: PanelsTopLeft,
  qa_engineer: FlaskConical,
  code_reviewer: ScanSearch,
  security_auditor: ShieldCheck,
  documentation_engineer: BookOpenText,
  release_manager: PackageCheck,
};

/** The face of an agent. It lights up while the agent is working. */
export function AgentIcon({
  agent,
  working = false,
  size = "md",
}: {
  agent: string | null;
  working?: boolean;
  size?: "sm" | "md" | "lg";
}) {
  const Icon = (agent && ICONS[agent as AgentRole]) || Cog;
  const box = { sm: "size-6 rounded-md", md: "size-9 rounded-[10px]", lg: "size-12 rounded-xl" };
  const drawing = { sm: "size-3.5", md: "size-[1.125rem]", lg: "size-6" };
  return (
    <span
      aria-hidden
      className={`inline-grid flex-none place-items-center border transition-[color,background-color,border-color,box-shadow] duration-500 ${box[size]} ${
        working
          ? "border-hot/60 bg-hot/15 text-hot shadow-[0_0_22px_-4px_rgb(255_140_50/0.7)]"
          : "border-edge bg-raised/70 text-muted"
      }`}
    >
      <Icon className={drawing[size]} strokeWidth={1.7} />
    </span>
  );
}
