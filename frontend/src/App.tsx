import { lazy } from "react";
import { Route, Routes } from "react-router";

import { Shell } from "./components/shell/Shell";
import { AgentsPage } from "./pages/AgentsPage";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { MonitorPage } from "./pages/MonitorPage";
import { NewProjectPage } from "./pages/NewProjectPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TestingPage } from "./pages/TestingPage";

// These show documents. The library that reads Markdown is only downloaded for them.
const AgentPage = lazy(async () => ({
  default: (await import("./pages/AgentPage")).AgentPage,
}));
const RunPage = lazy(async () => ({ default: (await import("./pages/run/RunPage")).RunPage }));
const ApplicationPage = lazy(async () => ({
  default: (await import("./pages/ApplicationPage")).ApplicationPage,
}));

export function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<DashboardPage />} />
        <Route path="new" element={<NewProjectPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="runs/:runId/:tab?" element={<RunPage />} />
        <Route path="monitor/:runId?" element={<MonitorPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="agents/:role" element={<AgentPage />} />
        <Route path="testing" element={<TestingPage />} />
        <Route path="applications" element={<ApplicationsPage />} />
        <Route path="applications/:applicationId" element={<ApplicationPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
