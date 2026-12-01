import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Search } from "lucide-react";

import { fetchJobs } from "@/api/jobs";
import type { JobSummary } from "@/api/types";
import { DataTable } from "@/components/business/DataTable";
import { EmptyState } from "@/components/business/EmptyState";
import { ErrorState } from "@/components/business/ErrorState";
import { StatusBadge, taskTypeLabel } from "@/components/business/StatusBadge";
import {
  TimeRangeFilter,
  timeRangeStart,
  type TimeRangeKey,
} from "@/components/business/TimeRangeFilter";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDuration, formatTime } from "@/lib/utils";

const PAGE_SIZE = 20;

const STATUS_FILTERS = [
  { value: "all", label: "全部状态" },
  { value: "running", label: "运行中" },
  { value: "queued", label: "排队中" },
  { value: "completed", label: "已完成" },
  { value: "failed", label: "失败" },
  { value: "interrupted", label: "已中断" },
];

/** 全局任务列表：类型/状态/时间筛选 + 搜索 + 分页。 */
export function JobListPanel({
  onSelect,
  selectedJobId,
}: {
  onSelect: (job: JobSummary) => void;
  selectedJobId?: string | null;
}) {
  const [page, setPage] = useState(0);
  const [status, setStatus] = useState("all");
  const [timeRange, setTimeRange] = useState<TimeRangeKey>("24h");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");

  const query = useQuery({
    queryKey: ["jobs", page, status, timeRange, debouncedSearch],
    queryFn: () =>
      fetchJobs({
        offset: page * PAGE_SIZE,
        limit: PAGE_SIZE,
        status: status === "all" ? undefined : status,
        from: timeRangeStart(timeRange),
        q: debouncedSearch || undefined,
      }),
  });

  const columns = useMemo<ColumnDef<JobSummary, unknown>[]>(
    () => [
      {
        accessorKey: "task_type",
        header: "任务类型",
        cell: ({ row }) => (
          <span className="font-medium">
            {taskTypeLabel(row.original.task_type)}
          </span>
        ),
      },
      {
        accessorKey: "status",
        header: "状态",
        cell: ({ row }) => <StatusBadge status={row.original.status} />,
      },
      {
        id: "summary",
        header: "输入摘要",
        cell: ({ row }) => {
          const summary = row.original.input_summary;
          const text =
            (summary?.query as string) ??
            (summary?.filename as string) ??
            (summary?.dataset as string) ??
            "";

          return (
            <span className="block max-w-72 truncate text-neutral-500">
              {text || "—"}
            </span>
          );
        },
      },
      {
        accessorKey: "duration_ms",
        header: "耗时",
        cell: ({ row }) => (
          <span className="tabular-nums text-neutral-600">
            {formatDuration(row.original.duration_ms)}
          </span>
        ),
      },
      {
        accessorKey: "created_at",
        header: "创建时间",
        cell: ({ row }) => (
          <span className="text-neutral-500">
            {formatTime(row.original.created_at)}
          </span>
        ),
      },
    ],
    [],
  );

  const rows = query.data?.items ?? [];
  const total = query.data?.total ?? 0;

  return (
    <div className="flex h-full flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-neutral-400" />
          <Input
            className="w-56 pl-8"
            placeholder="搜索任务…"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              window.setTimeout(() => {
                setDebouncedSearch(event.target.value);
              }, 400);
            }}
          />
        </div>

        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {STATUS_FILTERS.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <TimeRangeFilter value={timeRange} onChange={setTimeRange} />
      </div>

      <div className="min-h-0 flex-1 overflow-auto rounded-lg border border-neutral-200 bg-white">
        {query.isLoading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }).map((_, index) => (
              <Skeleton key={index} className="h-9 w-full" />
            ))}
          </div>
        ) : query.isError ? (
          <ErrorState
            message={String(query.error)}
            onRetry={() => void query.refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            title="没有符合条件的任务"
            description="运行 AI 功能后，任务会实时出现在这里。"
          />
        ) : (
          <DataTable
            columns={columns}
            data={rows}
            total={total}
            pageIndex={page}
            pageSize={PAGE_SIZE}
            onPageChange={setPage}
            onRowClick={onSelect}
          />
        )}
      </div>
    </div>
  );
}
