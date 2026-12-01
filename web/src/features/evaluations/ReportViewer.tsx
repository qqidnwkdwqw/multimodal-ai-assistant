import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Download, Table2 } from "lucide-react";

import {
  fetchReport,
  fetchReports,
  reportDownloadUrl,
} from "@/api/evaluations";
import type { ReportContent, ReportSummary } from "@/api/types";
import { DataTable } from "@/components/business/DataTable";
import { EmptyState } from "@/components/business/EmptyState";
import { ErrorState } from "@/components/business/ErrorState";
import { ScoreBadge } from "@/components/business/ScoreBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatTime } from "@/lib/utils";
import { RagScoreChart, RetrievalMetricChart } from "./MetricCharts";

/** 实验报告查看器：报告列表 + 指标图表 + 逐题表格 + 导出。 */
export function ReportViewer() {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["reports"],
    queryFn: () => fetchReports(),
  });

  const reportQuery = useQuery({
    queryKey: ["report", selectedId],
    queryFn: () => fetchReport(selectedId!, { includeQueries: true, limit: 200 }),
    enabled: selectedId !== null,
  });

  const reports = listQuery.data?.items ?? [];

  return (
    <div className="flex h-full min-h-0 gap-3">
      {/* 报告列表 */}
      <div className="w-64 shrink-0 space-y-1.5 overflow-auto rounded-lg border border-neutral-200 bg-white p-2">
        {listQuery.isLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : reports.length === 0 ? (
          <div className="py-8 text-center text-xs text-neutral-400">
            暂无实验报告
          </div>
        ) : (
          reports.map((report) => (
            <ReportListItem
              key={report.report_id}
              report={report}
              selected={report.report_id === selectedId}
              onClick={() => setSelectedId(report.report_id)}
            />
          ))
        )}
      </div>

      {/* 报告内容 */}
      <div className="min-w-0 flex-1 overflow-auto rounded-lg border border-neutral-200 bg-white p-4">
        {selectedId === null ? (
          <EmptyState
            title="选择一份报告查看"
            description="实验结果包含整体指标、分类统计与逐题详情。"
          />
        ) : reportQuery.isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-8 w-1/2" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : reportQuery.isError ? (
          <ErrorState
            message={String(reportQuery.error)}
            onRetry={() => void reportQuery.refetch()}
          />
        ) : (
          <ReportContent
            report={reportQuery.data!}
            onDownload={() => {
              window.open(reportDownloadUrl(selectedId), "_blank");
            }}
          />
        )}
      </div>
    </div>
  );
}

function ReportListItem({
  report,
  selected,
  onClick,
}: {
  report: ReportSummary;
  selected: boolean;
  onClick: () => void;
}) {
  const kindLabel: Record<string, string> = {
    retrieval_eval: "检索评估",
    retrieval_compare: "方法对比",
    rag_batch: "RAG 批量",
    unknown: "报告",
  };

  return (
    <button
      type="button"
      className={
        selected
          ? "block w-full cursor-pointer rounded-md bg-blue-50 p-2.5 text-left"
          : "block w-full cursor-pointer rounded-md p-2.5 text-left hover:bg-neutral-50"
      }
      onClick={onClick}
    >
      <div className="truncate text-sm font-medium">{report.name}</div>
      <div className="mt-0.5 flex items-center gap-1.5 text-xs text-neutral-400">
        <Badge variant={report.source === "job" ? "teal" : "default"}>
          {report.source === "job" ? "任务生成" : "本地"}
        </Badge>
        {kindLabel[report.kind] ?? report.kind}
      </div>
      {report.created_at && (
        <div className="mt-0.5 text-xs text-neutral-300">
          {formatTime(report.created_at)}
        </div>
      )}
    </button>
  );
}

function ReportContent({
  report,
  onDownload,
}: {
  report: ReportContent;
  onDownload: () => void;
}) {
  const summary = report.summary as Record<string, unknown>;
  const methods = summary.methods as
    | Record<string, { overall_metrics?: Record<string, number | null> }>
    | undefined;

  const methodComparison = summary.method_comparison as
    | Record<
        string,
        {
          faithfulness?: {
            macro_average_score?: number | null;
          } | null;
          answer_relevance?: {
            average_score?: number | null;
          } | null;
        }
      >
    | undefined;

  const overall = summary.overall_metrics as
    | Record<string, number | null>
    | undefined;

  const failureAnalysis = summary.failure_analysis as
    | Record<string, unknown>
    | undefined;

  const queryColumns = useMemo<ColumnDef<Record<string, unknown>, unknown>[]>(
    () => [
      {
        accessorKey: "method",
        header: "方法",
        cell: ({ row }) => (
          <Badge variant="default">{String(row.original.method)}</Badge>
        ),
      },
      {
        accessorKey: "query_id",
        header: "题目",
        cell: ({ row }) => (
          <code className="font-mono text-xs">
            {String(row.original.query_id)}
          </code>
        ),
      },
      {
        accessorKey: "query",
        header: "问题",
        cell: ({ row }) => (
          <span className="block max-w-96 truncate" title={String(row.original.query)}>
            {String(row.original.query)}
          </span>
        ),
      },
      {
        id: "recall",
        header: "Recall",
        cell: ({ row }) => (
          <ScoreBadge score={row.original.recall as number} digits={3} />
        ),
      },
      {
        id: "ndcg",
        header: "nDCG",
        cell: ({ row }) => (
          <ScoreBadge score={row.original.ndcg as number} digits={3} />
        ),
      },
      {
        id: "faithfulness",
        header: "忠实度",
        cell: ({ row }) =>
          row.original.faithfulness != null ? (
            <ScoreBadge
              score={row.original.faithfulness as number}
              digits={3}
            />
          ) : (
            <span className="text-neutral-300">—</span>
          ),
      },
      {
        id: "relevance",
        header: "相关性",
        cell: ({ row }) =>
          row.original.answer_relevance != null ? (
            <ScoreBadge
              score={row.original.answer_relevance as number}
              digits={3}
            />
          ) : (
            <span className="text-neutral-300">—</span>
          ),
      },
      {
        id: "miss",
        header: "命中",
        cell: ({ row }) =>
          row.original.complete_miss === true ? (
            <Badge variant="red">完全未命中</Badge>
          ) : (
            <Badge variant="green">已命中</Badge>
          ),
      },
    ],
    [],
  );

  const queries = (report.queries ?? []) as Record<string, unknown>[];

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-2">
        <Table2 className="h-4 w-4 text-teal-600" />
        <h3 className="text-base font-semibold">{report.name}</h3>
        <Button variant="outline" size="sm" className="ml-auto" onClick={onDownload}>
          <Download />
          导出 JSON
        </Button>
      </div>

      {methods && (
        <>
          <RetrievalMetricChart perMethod={methods} />

          {failureAnalysis && (
            <FailureSummary data={failureAnalysis} />
          )}
        </>
      )}

      {methodComparison && (
        <RagScoreChart perMethod={methodComparison} />
      )}

      {overall && !methods && !methodComparison && (
        <div className="grid grid-cols-3 gap-3">
          {Object.entries(overall).map(([metric, value]) => (
            <div
              key={metric}
              className="rounded-md border border-neutral-200 p-3 text-center"
            >
              <div className="text-xs text-neutral-400">{metric}</div>
              <div className="text-xl font-semibold tabular-nums">
                {value?.toFixed(4) ?? "—"}
              </div>
            </div>
          ))}
        </div>
      )}

      {queries.length > 0 && (
        <div>
          <h4 className="mb-2 text-sm font-semibold">
            逐题结果（{report.total_queries ?? queries.length} 条）
          </h4>
          <DataTable columns={queryColumns} data={queries} pageSize={20} />
        </div>
      )}
    </div>
  );
}

function FailureSummary({ data }: { data: Record<string, unknown> }) {
  return (
    <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
      <FailureStat
        label="完全未命中题目"
        value={String(data.complete_miss_query_count ?? 0)}
        tone="red"
      />
      <FailureStat
        label="存在漏检题目"
        value={String(data.incomplete_query_count ?? 0)}
        tone="amber"
      />
      <FailureStat
        label="高度相关漏检"
        value={String(data.missed_high_relevance_count ?? 0)}
        tone="amber"
      />
      <FailureStat
        label="部分相关漏检"
        value={String(data.missed_partial_relevance_count ?? 0)}
        tone="default"
      />
    </div>
  );
}

function FailureStat({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "red" | "amber" | "default";
}) {
  const tones: Record<string, string> = {
    red: "border-red-200 bg-red-50 text-red-700",
    amber: "border-amber-200 bg-amber-50 text-amber-700",
    default: "border-neutral-200 bg-neutral-50 text-neutral-700",
  };

  return (
    <div className={`rounded-md border p-3 text-center ${tones[tone]}`}>
      <div className="text-xl font-semibold tabular-nums">{value}</div>
      <div className="text-xs opacity-70">{label}</div>
    </div>
  );
}
