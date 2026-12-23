import { useQuery } from "@tanstack/react-query";
import {
  AppWindow,
  Bot,
  FlaskConical,
  FolderKanban,
  Gauge,
  type LucideIcon,
  Menu,
  Plus,
  Radar,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { Suspense, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";

import { useLiveOverview } from "../../api/live";
import { dashboard, system } from "../../api/queries";
import { Loading, Mark } from "../ui";
import { Brand } from "./Brand";

const SECTIONS: { to: string; label: string; icon: LucideIcon; also?: string }[] = [
  { to: "/", label: "Dashboard", icon: Gauge },
  { to: "/new", label: "New project", icon: Plus },
  { to: "/projects", label: "Projects", icon: FolderKanban, also: "/runs" },
  { to: "/monitor", label: "Execution monitor", icon: Radar },
  { to: "/agents", label: "Agents", icon: Bot },
  { to: "/testing", label: "Testing center", icon: FlaskConical },
  { to: "/applications", label: "Applications", icon: AppWindow },
  { to: "/settings", label: "Settings", icon: SlidersHorizontal },
];

export function Shell() {
  const overview = useQuery(dashboard());
  useLiveOverview(overview.data ? (overview.data.events[0]?.seq ?? 0) : undefined);
  const warm = overview.data?.active.some((run) => run.activity === "running") ?? false;
  const [open, setOpen] = useState(false);

  return (
    <>
      <div className="hall" data-warm={warm} />
      <a
        href="#content"
        className="button button-primary fixed top-3 left-3 z-50 -translate-y-20 focus:translate-y-0"
      >
        Skip to the content
      </a>
      <div className="lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-edge bg-floor/80 px-4 py-3 backdrop-blur-lg lg:hidden">
          <Brand />
          <button
            type="button"
            className="button button-quiet px-2.5"
            aria-expanded={open}
            aria-controls="sections"
            aria-label={open ? "Close the menu" : "Open the menu"}
            onClick={() => setOpen(!open)}
          >
            {open ? <X aria-hidden /> : <Menu aria-hidden />}
          </button>
        </header>
        <aside
          id="sections"
          className={`${open ? "flex" : "hidden"} fixed inset-x-0 top-[3.6rem] bottom-0 z-20 flex-col bg-floor/95 px-4 pb-6 backdrop-blur-xl lg:sticky lg:top-0 lg:flex lg:h-dvh lg:bg-transparent lg:px-5 lg:py-7 lg:backdrop-blur-none`}
        >
          <div className="hidden lg:block">
            <Brand />
          </div>
          <Sections onChoose={() => setOpen(false)} />
          <Readiness />
        </aside>
        <main
          id="content"
          className="mx-auto w-full max-w-[92rem] min-w-0 px-4 py-6 sm:px-6 lg:px-9 lg:py-9"
        >
          <Suspense fallback={<Loading lines={10} />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </>
  );
}

/** The sections are stations of a vertical line, and the lit one is where you are. */
function Sections({ onChoose }: { onChoose: () => void }) {
  const { pathname } = useLocation();
  return (
    <nav aria-label="Sections" className="mt-6 lg:mt-10">
      <ul className="relative flex flex-col gap-0.5 before:absolute before:inset-y-4 before:left-[0.3125rem] before:w-px before:bg-edge-strong">
        {SECTIONS.map(({ to, label, icon: Icon, also }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={to === "/"}
              onClick={onChoose}
              className={({ isActive }) => {
                const here = isActive || (also !== undefined && pathname.startsWith(also));
                return `group flex items-center gap-3 rounded-lg py-2 pr-3 text-[0.9rem] font-[540] transition-colors ${here ? "text-text [--node:var(--color-hot)] [--glow:0_0_10px_1px_rgb(255_140_50/0.75)]" : "text-muted hover:text-text [--node:#4a5b61] hover:[--node:var(--color-muted)]"}`;
              }}
            >
              <span
                aria-hidden
                className="relative size-[0.6875rem] flex-none rounded-full border-[3px] border-floor bg-[var(--node)] shadow-[var(--glow,none)] transition-[background-color,box-shadow] duration-300"
              />
              <Icon aria-hidden className="ml-1 size-[1.0625rem] flex-none opacity-80" />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** Whether this machine has everything a run needs. */
function Readiness() {
  const { data } = useQuery({ ...system(), staleTime: 60_000 });
  if (!data) return null;
  const missing = data.components.filter((component) => !component.ready);
  const model = data.components.find((component) => component.key === "model");
  return (
    <Link
      to="/settings"
      className="mt-auto flex items-start gap-2.5 rounded-xl border border-edge px-3.5 py-3 text-sm transition-colors hover:border-edge-strong"
    >
      <span className="mt-0.5">
        <Mark tone={missing.length ? "bad" : "ok"} />
      </span>
      <span className="min-w-0">
        <span className="block font-[540]">
          {missing.length ? "Something is missing" : "Ready to build"}
        </span>
        <span className="line-clamp-2 text-faint">
          {missing.length ? missing.map((component) => component.name).join(", ") : model?.detail}
        </span>
      </span>
    </Link>
  );
}
