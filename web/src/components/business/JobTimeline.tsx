import { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Loader2,
  SkipForward,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import type { StageEvent } from "@/api/types";
import { cn, formatDuration } from "@/lib/utils";
import { JsonViewer } from "./JsonViewer";

export interface StageGroup {
  key: string;
  stageName: string;
  instanceId: string | null;
  label: string;
  events: StageEvent[];
  startedAt: string | null;
  finishedAt: string | null;
  durationMs: number | null;
  finalEventType: string;
}

/** 把事件流按（实例 ID + 阶段名）聚合为阶段组。 */
export function groupEvents(events: StageEvent[]): StageGroup[] {
  const groups = new Map<string, StageGroup>();

  for (const event of events) {
    const key = `${event.stage_instance_id ?? ""}::${event.stage_name}`;

    let group = groups.get(key);

    if (!group) {
      group = {
        key,
        stageName: event.stage_name,
        instanceId: event.stage_instance_id,
        label: event.stage_name,
        events: [],
        startedAt: null,
        finishedAt: null,
        durationMs: null,
        finalEventType: "started",
      };
      groups.set(key, group);
    }

    group.events.push(event);

    if (event.started_at) group.startedAt = event.started_at;
    if (event.finished_at) group.finishedAt = event.finished_at;
    if (event.duration_ms != null) group.durationMs = event.duration_ms;

    if (event.event_type !== "progress") {
      group.finalEventType = event.event_type;
    }
  }

  return [...groups.values()];
}

function EventIcon({ eventType }: { eventType: string }) {
  switch (eventType) {
    case "completed":
      return <CheckCircle2 className="h-4 w-4 text-emerald-500" />;
    case "failed":
      return <AlertTriangle className="h-4 w-4 text-red-500" />;
    case "skipped":
      return <SkipForward className="h-4 w-4 text-amber-500" />;
    case "started":
    case "progress":
      return <Loader2 className="h-4 w-4 animate-spin text-blue-500" />;
    default:
      return <Circle className="h-4 w-4 text-neutral-300" />;
  }
}

/** 阶段时间线：真实耗时、摘要数据与失败详情。 */
export function JobTimeline({ events }: { events: StageEvent[] }) {
  const groups = useMemo(() => groupEvents(events), [events]);
  const [expandedKey, setExpandedKey] = useState<string | null>(null);

  if (groups.length === 0) {
    return (
      <div className="py-8 text-center text-sm text-neutral-400">
        暂无阶段事件
      </div>
    );
  }

  return (
    <ol className="relative space-y-0">
      {groups.map((group, index) => {
        const isExpanded = expandedKey === group.key;
        const progressEvents = group.events.filter(
          (event) => event.event_type === "progress",
        );
        const lastProgress = progressEvents[progressEvents.length - 1];
        const completedEvents = group.events.filter(
          (event) =>
            event.event_type === "completed" ||
            event.event_type === "failed" ||
            event.event_type === "skipped",
        );
        const finalEvent = completedEvents[completedEvents.length - 1];
        const hasDetails = Boolean(
          finalEvent?.output_summary || finalEvent?.error || lastProgress,
        );

        return (
          <li key={group.key} className="relative pb-2 pl-7">
            {index < groups.length - 1 && (
              <span className="absolute left-[7px] top-5 h-full w-px bg-neutral-200" />
            )}

            <span className="absolute left-0 top-1">
              <EventIcon eventType={group.finalEventType} />
            </span>

            <button
              type="button"
              className={cn(
                "flex w-full flex-wrap items-center gap-2 rounded px-1 py-0.5 text-left text-sm hover:bg-neutral-50",
                !hasDetails && "cursor-default",
              )}
              onClick={() =>
                hasDetails &&
                setExpandedKey(isExpanded ? null : group.key)
              }
            >
              <span className="font-medium">{group.label}</span>
              {group.instanceId && (
                <span className="max-w-40 truncate text-xs text-neutral-400">
                  {group.instanceId}
                </span>
              )}
              <span className="ml-auto text-xs text-neutral-400 tabular-nums">
                {formatDuration(group.durationMs)}
              </span>
            </button>

            {isExpanded && finalEvent && (
              <div className="ml-1 mt-1 rounded-md border border-neutral-200 bg-neutral-50 p-3 text-xs">
                <div className="flex flex-wrap gap-2">
                  <Badge variant="default">
                    {group.finalEventType}
                  </Badge>
                  {finalEvent.error && (
                    <Badge variant="red">
                      {(finalEvent.error.error_type as string) ??
                        "失败"}
                    </Badge>
                  )}
                </div>

                {finalEvent.output_summary && (
                  <div className="mt-2">
                    <div className="mb-1 text-neutral-500">输出摘要</div>
                    <JsonViewer data={finalEvent.output_summary} />
                  </div>
                )}

                {finalEvent.error && (
                  <div className="mt-2">
                    <div className="mb-1 text-neutral-500">错误信息</div>
                    <JsonViewer data={finalEvent.error} />
                  </div>
                )}

                {lastProgress && (
                  <div className="mt-2">
                    <div className="mb-1 text-neutral-500">最新进度</div>
                    <JsonViewer data={lastProgress.output_summary ?? {}} />
                  </div>
                )}
              </div>
            )}
          </li>
        );
      })}
      <Separator className="mt-1" />
    </ol>
  );
}
