import type { LucideIcon } from "lucide-react";
import { Inbox } from "lucide-react";

export function EmptyState({
  icon: Icon = Inbox,
  title = "暂无数据",
  description,
  action,
}: {
  icon?: LucideIcon;
  title?: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-16 text-center">
      <div className="rounded-full bg-neutral-100 p-3 text-neutral-400">
        <Icon className="h-6 w-6" />
      </div>
      <div className="text-sm font-medium text-neutral-600">{title}</div>
      {description && (
        <div className="max-w-sm text-xs text-neutral-400">
          {description}
        </div>
      )}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
