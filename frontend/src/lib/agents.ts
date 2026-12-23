import type { AgentRole } from "../api/types";

export const AGENT_NAMES: Record<AgentRole, string> = {
  product_analyst: "Product Analyst",
  architect: "Software Architect",
  planner: "Project Planner",
  backend_developer: "Backend Developer",
  frontend_developer: "Frontend Developer",
  qa_engineer: "QA Engineer",
  code_reviewer: "Code Reviewer",
  security_auditor: "Security Auditor",
  documentation_engineer: "Documentation Engineer",
  release_manager: "Release Manager",
};

/** Whatever is not the work of an agent is done by the platform: templates, tools, packaging. */
export function agentName(role: string | null): string {
  return role && role in AGENT_NAMES ? AGENT_NAMES[role as AgentRole] : "Platform";
}
