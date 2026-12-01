import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Database,
  FileUp,
  FlaskConical,
  Loader2,
  MessageSquareText,
  Server,
} from "lucide-react";
import { Link } from "react-router-dom";

import { fetchJobs } from "@/api/jobs";
import { fetchSystemStatus } from "@/api/system";
import { EmptyState } from "@/components/business/EmptyState";
import { StatCard } from "@/components/business/StatCard";
import { StatusBadge, taskTypeLabel } from "@/components/business/StatusBadge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatTime } from "@/lib/utils";

/** 项目总览：系统状态、核心指标与快捷入口。 */
export function OverviewPage() {
  const statusQuery = useQuery({
    queryKey: ["status"],
    queryFn: () => fetchSystemStatus(),
    refetchInterval: 15_000,
  });

  const jobsQuery = useQuery({
    queryKey: ["jobs", "recent"],
    queryFn: () => fetchJobs({ limit: 8 }),
    refetchInterval: 15_000,
  });

  const status = statusQuery.data;
  const resources = (status?.resources ?? {}) as Record<string, unknown>;
  const observability = (resources.observability ?? {}) as Record<
    string,
    number
  >;

  const recentJobs = jobsQuery.data?.items ?? [];

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      {/* 运行状态条 */}
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-neutral-200 bg-white px-4 py-3">
        <span className="inline-flex items-center gap-2 text-sm font-medium">
          <Server className="h-4 w-4 text-emerald-500" />
          后端运行中
        </span>
        <span className="text-xs text-neutral-400">
          版本 {status?.version ?? "—"} · Python{" "}
          {status?.python_version ?? "—"} · 启动于{" "}
          {formatTime(status?.started_at)}
        </span>
        <span className="ml-auto inline-flex items-center gap-2 text-xs">
          <span
            className={
              resources.embedding_model_loaded
                ? "text-emerald-600"
                : "text-neutral-400"
            }
          >
            Embedding 模型：
            {resources.embedding_model_loaded ? "已加载" : "未加载（首次使用自动加载）"}
          </span>
          <span className="text-neutral-300">|</span>
          <span className="text-neutral-500">
            检索器缓存：{resources.retriever_initialized ? "已就绪" : "待初始化"}
          </span>
        </span>
      </div>

      {/* 核心指标 */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          icon={Database}
          label="已登记文档"
          value={
            resources.document_count != null
              ? String(resources.document_count)
              : "—"
          }
          tone="blue"
        />
        <StatCard
          icon={Activity}
          label="运行中任务"
          value={observability.running_jobs ?? 0}
          tone="teal"
        />
        <StatCard
          icon={FlaskConical}
          label="失败任务（累计）"
          value={observability.failed_jobs ?? 0}
          tone="red"
        />
        <StatCard
          icon={Loader2}
          label="已中断任务"
          value={observability.interrupted_jobs ?? 0}
          tone="amber"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* 最近任务 */}
        <div className="rounded-lg border border-neutral-200 bg-white p-4 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">近期任务</h2>
            <Link
              to="/observatory"
              className="text-xs text-blue-600 hover:underline"
            >
              查看全部 →
            </Link>
          </div>

          {statusQuery.isLoading ? (
            <Skeleton className="h-32 w-full" />
          ) : recentJobs.length === 0 ? (
            <EmptyState
              title="还没有任务"
              description="上传文档、发起问答或运行实验后，任务会出现在这里。"
            />
          ) : (
            <ul className="divide-y divide-neutral-100">
              {recentJobs.map((job) => (
                <li key={job.job_id}>
                  <Link
                    to={`/observatory?job=${job.job_id}`}
                    className="flex items-center gap-3 py-2 text-sm hover:bg-neutral-50"
                  >
                    <span className="w-24 shrink-0 font-medium">
                      {taskTypeLabel(job.task_type)}
                    </span>
                    <StatusBadge status={job.status} />
                    <span className="min-w-0 flex-1 truncate text-xs text-neutral-400">
                      {String(
                        job.input_summary?.query ??
                          job.input_summary?.filename ??
                          job.input_summary?.dataset ??
                          "",
                      )}
                    </span>
                    <span className="shrink-0 text-xs text-neutral-400">
                      {formatTime(job.created_at)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* 快捷入口 */}
        <div className="space-y-3">
          <h2 className="text-sm font-semibold">快捷操作</h2>
          <div className="space-y-2">
            <QuickAction
              icon={FileUp}
              title="上传文档"
              description="批量导入 PDF 到知识库"
              to="/workbench/documents"
            />
            <QuickAction
              icon={MessageSquareText}
              title="发起问答"
              description="带证据引用的 RAG 回答"
              to="/workbench/chat"
            />
            <QuickAction
              icon={FlaskConical}
              title="运行实验"
              description="检索对比与批量评估"
              to="/workbench/evaluations"
            />
            <QuickAction
              icon={Activity}
              title="运行观测"
              description="任务阶段与耗时分析"
              to="/observatory"
            />
          </div>
        </div>
      </div>
    </div>
  );
}

function QuickAction({
  icon: Icon,
  title,
  description,
  to,
}: {
  icon: typeof FileUp;
  title: string;
  description: string;
  to: string;
}) {
  return (
    <Link to={to} className="block">
      <Button
        variant="outline"
        className="h-auto w-full justify-start gap-3 px-3 py-3"
      >
        <span className="rounded-md bg-blue-50 p-2 text-blue-600">
          <Icon className="h-4 w-4" />
        </span>
        <span className="text-left">
          <span className="block text-sm font-medium">{title}</span>
          <span className="block text-xs font-normal text-neutral-400">
            {description}
          </span>
        </span>
      </Button>
    </Link>
  );
}
