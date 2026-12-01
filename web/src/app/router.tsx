import { createBrowserRouter } from "react-router-dom";

import { AppShell } from "./AppShell";
import { OverviewPage } from "@/pages/OverviewPage";
import { WorkbenchPage } from "@/pages/WorkbenchPage";
import { ObservatoryPage } from "@/pages/ObservatoryPage";
import { ArchitecturePage } from "@/pages/ArchitecturePage";
import { SettingsPage } from "@/pages/SettingsPage";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: "workbench/:section?", element: <WorkbenchPage /> },
      { path: "observatory", element: <ObservatoryPage /> },
      { path: "architecture", element: <ArchitecturePage /> },
      { path: "settings", element: <SettingsPage /> },
    ],
  },
]);
