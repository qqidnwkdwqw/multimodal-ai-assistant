import type { LucideIcon } from "lucide-react";

/** 统计卡片：克制样式，信息优先。 */
export function StatCard({
  icon: Icon,
  label,
  value,
  hint,
  tone = "default",
}: {
  icon: LucideIcon;
  label: string;
  value: string | number;
  hint?: string;
  tone?: "default" | "blue" | "teal" | "amber" | "red";
}) {
  const tones: Record<string, string> = {
    default: "text-neutral-600",
    blue: "text-blue-600",
    teal: "text-teal-600",
    amber: "text-amber-600",
    red: "text-red-600",
  };

  return (
    <div className="flex items-start gap-3 rounded-lg border border-neutral-200 bg-white p-4">
      <div
        className={`mt-0.5 rounded-md bg-neutral-100 p-2 ${tones[tone]}`}
      >
        <Icon className="h-4 w-4" />
      </div>
      <div className="min-w-0">
        <div className="text-xs text-neutral-500">{label}</div>
        <div className="truncate text-xl font-semibold tabular-nums">
          {value}
        </div>
        {hint && <div className="text-xs text-neutral-400">{hint}</div>}
      </div>
    </div>
  );
}
