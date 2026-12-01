import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  FlaskConical,
  LayoutDashboard,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Sparkles,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { CommandPalette } from "./CommandPalette";
import { useUiStore } from "@/stores/ui";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { to: "/", label: "项目总览", icon: LayoutDashboard, end: true },
  { to: "/workbench/documents", label: "AI 工作台", icon: Sparkles },
  { to: "/observatory", label: "运行观测", icon: Activity },
  { to: "/architecture", label: "模块架构", icon: FlaskConical },
  { to: "/settings", label: "系统设置", icon: Settings },
];

/** 应用外壳：可折叠侧边栏 + 顶栏 + 内容区。 */
export function AppShell() {
  const collapsed = useUiStore((state) => state.sidebarCollapsed);
  const setCollapsed = useUiStore((state) => state.setSidebarCollapsed);
  const setCommandPaletteOpen = useUiStore(
    (state) => state.setCommandPaletteOpen,
  );

  return (
    <div className="flex h-full">
      {/* 侧边栏 */}
      <aside
        className={cn(
          "flex shrink-0 flex-col border-r border-neutral-200 bg-white transition-all",
          collapsed ? "w-14" : "w-52",
        )}
      >
        <div className="flex h-14 items-center gap-2 border-b border-neutral-200 px-3">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-accent text-xs font-bold text-white">
            AI
          </div>
          {!collapsed && (
            <span className="truncate text-sm font-semibold">
              多模态 AI 助手
            </span>
          )}
        </div>

        <nav className="flex-1 space-y-1 p-2">
          {NAV_ITEMS.map((item) => (
            <Tooltip key={item.to} delayDuration={300}>
              <TooltipTrigger asChild>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-3 rounded-md px-2.5 py-2 text-sm transition-colors",
                      isActive
                        ? "bg-blue-50 font-medium text-blue-700"
                        : "text-neutral-600 hover:bg-neutral-100",
                      collapsed && "justify-center px-0",
                    )
                  }
                >
                  <item.icon className="h-4 w-4 shrink-0" />
                  {!collapsed && item.label}
                </NavLink>
              </TooltipTrigger>
              {collapsed && (
                <TooltipContent side="right">{item.label}</TooltipContent>
              )}
            </Tooltip>
          ))}
        </nav>

        <div className="border-t border-neutral-200 p-2">
          <Button
            variant="ghost"
            size="sm"
            className={cn("w-full justify-start", collapsed && "justify-center px-0")}
            onClick={() => setCollapsed(!collapsed)}
            title={collapsed ? "展开侧边栏" : "折叠侧边栏"}
          >
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            {!collapsed && "折叠"}
          </Button>
        </div>
      </aside>

      {/* 主区域 */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-neutral-200 bg-white px-4">
          <button
            type="button"
            className="flex cursor-pointer items-center gap-2 rounded-md border border-neutral-200 px-3 py-1.5 text-xs text-neutral-400 transition-colors hover:bg-neutral-50"
            onClick={() => setCommandPaletteOpen(true)}
          >
            <span>搜索或跳转</span>
            <kbd className="rounded bg-neutral-100 px-1.5 py-0.5 font-mono text-[10px]">
              Ctrl K
            </kbd>
          </button>

          <span className="ml-auto text-xs text-neutral-400">
            多模态 AI 学习与研究助手 · Web 平台
          </span>
        </header>

        <main className="min-h-0 flex-1 overflow-hidden">
          <Outlet />
        </main>
      </div>

      <CommandPalette />
    </div>
  );
}
