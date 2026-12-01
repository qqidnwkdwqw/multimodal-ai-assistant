import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  FileText,
  FlaskConical,
  LayoutDashboard,
  MessageSquareText,
  Search,
  Settings,
} from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useUiStore } from "@/stores/ui";

const COMMANDS = [
  {
    group: "页面",
    items: [
      { label: "项目总览", to: "/", icon: LayoutDashboard },
      { label: "AI 工作台 · 文档与知识库", to: "/workbench/documents", icon: FileText },
      { label: "AI 工作台 · 检索与问答", to: "/workbench/chat", icon: MessageSquareText },
      { label: "AI 工作台 · 实验与评估", to: "/workbench/evaluations", icon: FlaskConical },
      { label: "AI 工作台 · 结果中心", to: "/workbench/results", icon: Search },
      { label: "运行观测", to: "/observatory", icon: Activity },
      { label: "模块架构", to: "/architecture", icon: Activity },
      { label: "系统设置", to: "/settings", icon: Settings },
    ],
  },
];

/** Command Palette：Ctrl+K 唤起，键盘导航跳转。 */
export function CommandPalette() {
  const open = useUiStore((state) => state.commandPaletteOpen);
  const setOpen = useUiStore((state) => state.setCommandPaletteOpen);
  const navigate = useNavigate();

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen(!open);
      }
    };

    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, setOpen]);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent hideClose className="max-w-lg gap-0 p-0">
        <DialogHeader className="sr-only">
          <DialogTitle>快捷导航</DialogTitle>
        </DialogHeader>

        <div className="space-y-1 p-2">
          {COMMANDS.map((group) => (
            <div key={group.group}>
              <div className="px-2 py-1 text-xs text-neutral-400">
                {group.group}
              </div>
              {group.items.map((item) => (
                <button
                  key={item.to}
                  type="button"
                  className="flex w-full cursor-pointer items-center gap-3 rounded-md px-2 py-2 text-sm hover:bg-neutral-100"
                  onClick={() => {
                    navigate(item.to);
                    setOpen(false);
                  }}
                >
                  <item.icon className="h-4 w-4 text-neutral-400" />
                  {item.label}
                </button>
              ))}
            </div>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
