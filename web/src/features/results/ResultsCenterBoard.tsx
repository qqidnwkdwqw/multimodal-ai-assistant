import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useNavigate } from "react-router-dom";

import { fetchJobs } from "@/api/jobs";
import { fetchReports } from "@/api/evaluations";
import type { JobSummary, ReportSummary } from "@/api/types";
import { DataTable } from "@/components/business/DataTable";
import { EmptyState } from "@/components/business/EmptyState";
import { ErrorState } from "@/components/business/ErrorState";
import { StatusBadge, taskTypeLabel } from "@/components/business/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDuration, formatTime } from "@/lib/utils";

type BoardKind = "documents" | "search" | "rag" | "evaluations";

const KIND_LABELS: Record<BoardKind, string> = {
  documents: "文档处理",
  search: "检索结果",
  rag: "RAG 问答",
  evaluations: "实验报告",
};

/** 结果中心：统一聚合文档/检索/RAG/实验的结果，复用 Job 与报告数据。 */
export function ResultsCenterBoard() {
  const [kind, setKind] = useState<BoardKind>("rag");
  const navigate = useNavigate();

  return (
    <div className="flex h-full flex-col gap-3">
      <div className="flex items-center gap-2">
        <Select
          value={kind}
          onValueChange={(value) => setKind(value as BoardKind)}
        >
          <SelectTrigger className="w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(Object.keys(KIND_LABELS) as BoardKind[]).map((key) => (
              <SelectItem key={key} value={key}>
                {KIND_LABELS[key]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="min-h-0 flex-1 overflow-auto rounded-lg border border-neutral-200 bg-white">
        {kind === "evaluations" ? (
          <ReportBoard />
        ) : (
          <JobBoard
            kind={kind}
            onOpen={(jobId) => navigate(`/observatory?job=${jobId}`)}
          />
        )}
      </div>
    </div>
  );
}

function JobBoard({
  kind,
  onOpen,
}: {
  kind: "documents" | "search" | "rag";
  onOpen: (jobId: string) => void;
}) {
  const taskTypes =
    kind === "documents"
      ? ["document_import", "document_batch_import", "directory_import"]
      : kind === "search"
        ? ["search"]
        : ["rag_ask", "rag_evaluate"];

  const query = useQuery({
    queryKey: ["jobs", "results", kind],
    queryFn: () => fetchJobs({ limit: 100 }),
  });

  const rows = useMemo(
    () =>
      (query.data?.items ?? []).filter((job) =>
        taskTypes.includes(job.task_type),
      ),
    [query.data, taskTypes],
  );

  const columns = useMemo<ColumnDef<JobSummary, unknown>[]>(
    () => [
      {
        accessorKey: "task_type",
        header: "类型",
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
        id: "content",
        header: "内容摘要",
        cell: ({ row }) => {
          const input = row.original.input_summary ?? {};
          const result = row.original.result_summary ?? {};

          const text =
            (result.answer_preview as string) ??
            (input.query as string) ??
            (result.original_filename as string) ??
            (input.filename as string) ??
            "";

          return (
            <span
              className="block max-w-96 truncate text-neutral-600"
              title={text}
            >
              {text || "—"}
            </span>
          );
        },
      },
      {
        id: "metrics",
        header: "关键结果",
        cell: ({ row }) => {
          const result = row.original.result_summary ?? {};

          if (result.chunk_count != null) {
            return (
              <Badge variant="teal">
                {String(result.chunk_count)} 块
              </Badge>
            );
          }

          if (result.result_count != null) {
            return (
              <Badge variant="teal">
                {String(result.result_count)} 条结果
              </Badge>
            );
          }

          const faithfulness =
            (result.faithfulness as Record<string, unknown> | null) ?? null;

          if (faithfulness?.faithfulness_score != null) {
            return (
              <Badge variant="teal">
                忠实度{" "}
                {Number(faithfulness.faithfulness_score).toFixed(2)}
              </Badge>
            );
          }

          return <span className="text-neutral-300">—</span>;
        },
      },
      {
        accessorKey: "duration_ms",
        header: "耗时",
        cell: ({ row }) => (
          <span className="tabular-nums text-neutral-500">
            {formatDuration(row.original.duration_ms)}
          </span>
        ),
      },
      {
        accessorKey: "created_at",
        header: "时间",
        cell: ({ row }) => (
          <span className="text-neutral-500">
            {formatTime(row.original.created_at)}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        cell: ({ row }) => (
          <Button
            variant="outline"
            size="sm"
            onClick={() => onOpen(row.original.job_id)}
          >
            查看详情
          </Button>
        ),
      },
    ],
    [onOpen],
  );

  if (query.isLoading) {
    return (
      <div className="space-y-2 p-4">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    );
  }

  if (query.isError) {
    return <ErrorState message={String(query.error)} />;
  }

  return (
    <DataTable
      columns={columns}
      data={rows}
      emptyText={`暂无${KIND_LABELS[kind]}结果`}
    />
  );
}

function ReportBoard() {
  const query = useQuery({
    queryKey: ["reports"],
    queryFn: () => fetchReports(),
  });

  const columns = useMemo<ColumnDef<ReportSummary, unknown>[]>(
    () => [
      {
        accessorKey: "name",
        header: "报告",
        cell: ({ row }) => (
          <span className="font-medium">{row.original.name}</span>
        ),
      },
      {
        accessorKey: "kind",
        header: "类型",
        cell: ({ row }) => (
          <Badge variant="teal">{row.original.kind}</Badge>
        ),
      },
      {
        accessorKey: "source",
        header: "来源",
        cell: ({ row }) => (
          <Badge variant={row.original.source === "job" ? "blue" : "default"}>
            {row.original.source === "job" ? "任务生成" : "本地"}
          </Badge>
        ),
      },
      {
        accessorKey: "created_at",
        header: "生成时间",
        cell: ({ row }) => (
          <span className="text-neutral-500">
            {formatTime(row.original.created_at)}
          </span>
        ),
      },
      {
        accessorKey: "size_bytes",
        header: "大小",
        cell: ({ row }) => (
          <span className="tabular-nums text-neutral-500">
            {(row.original.size_bytes / 1024).toFixed(1)} KB
          </span>
        ),
      },
    ],
    [],
  );

  if (query.isLoading) {
    return <Skeleton className="m-4 h-40" />;
  }

  if (query.isError) {
    return <ErrorState message={String(query.error)} />;
  }

  const reports = query.data?.items ?? [];

  if (reports.length === 0) {
    return (
      <EmptyState
        title="暂无实验报告"
        description="在「实验与评估」中运行实验后，报告会汇总到这里。"
      />
    );
  }

  return <DataTable columns={columns} data={reports} />;
}
