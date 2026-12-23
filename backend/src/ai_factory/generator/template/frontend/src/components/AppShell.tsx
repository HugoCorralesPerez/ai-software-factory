import type { ReactNode } from "react";
import { NavLink } from "react-router";

import { APP_NAME } from "../lib/config";

export interface NavigationItem {
  to: string;
  label: string;
}

interface AppShellProps {
  navigation: NavigationItem[];
  children: ReactNode;
}

/** Page frame: navigation on the side (on top for small screens) and the current page. */
export function AppShell({ navigation, children }: AppShellProps) {
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_1fr]">
      <aside className="border-line bg-surface max-lg:border-b lg:sticky lg:top-0 lg:h-dvh lg:border-r">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 p-4 lg:flex-col lg:items-stretch lg:p-6">
          <p className="text-base font-semibold tracking-tight">{APP_NAME}</p>
          <nav aria-label="Main" className="flex flex-wrap gap-1 lg:mt-4 lg:flex-col">
            {navigation.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-2 text-sm transition-colors ${
                    isActive
                      ? "bg-sunken font-medium text-accent-strong"
                      : "text-muted hover:bg-sunken hover:text-ink"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </aside>
      <main className="mx-auto w-full max-w-6xl space-y-6 p-4 sm:p-8">{children}</main>
    </div>
  );
}
