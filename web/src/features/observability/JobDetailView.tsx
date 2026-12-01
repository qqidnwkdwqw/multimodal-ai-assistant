import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2, PackageOpen } from "lucide-react";

import { fetchJob, fetchJobArtifact } from "@/api/jobs";
import type { JobDetail } from "@/api/types";
import { ErrorState } from "@/components/business/ErrorState";
import { JobTimeline } from "@/components/business/JobTimeline";
import { JsonViewer } from "@/components/business/JsonViewer";
import { StatusBadge, taskTypeLabel } from "@/components/business/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { useJobStream } from "@/hooks/useJobStream";
import { formatDuration, formatTime } from "@/lib/utils";

/** 任务详情：状态头 + 实时阶段时间线 + 中间产物。 */
export function JobDetailView({ jobId }: { jobId: string }) {
  const query = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => fetchJob(jobId),
  });

  const stream = useJobStream(jobId);

  const job = query.data;

  if (query.isLoading) {
    return (
      <div className="space-y-3 p-6">
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (query.isError || !job) {
    return (
      <ErrorState
        message="任务详情加载失败"
        onRetry={() => void query.refetch()}
      />
    );
  }

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-neutral-200 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-base font-semibold">
            {taskTypeLabel(job.task_type)}
          </h2>
          <StatusBadge status={job.status} />
          {!job.finished_at && job.status === "running" && (
            <span className="inline-flex items-center gap-1 text-xs text-blue-600">
              <Loader2 className="h-3 w-3 animate-spin" />
              实时更新中
            </span>
          )}
          <code className="ml-auto rounded bg-neutral-100 px-2 py-0.5 font-mono text-xs text-neutral-500">
            {job.job_id}
          </code>
        </div>

        <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
          <JobMeta label="创建时间" value={formatTime(job.created_at)} />
          <JobMeta label="开始时间" value={formatTime(job.started_at)} />
          <JobMeta label="结束时间" value={formatTime(job.finished_at)} />
          <JobMeta
            label="总耗时"
            value={formatDuration(job.duration_ms)}
          />
        </dl>

        {job.error && (
          <div className="mt-3 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            <div className="font-medium">
              {job.error.type}：{job.error.message}
            </div>
          </div>
        )}

        {job.result_summary && (
          <details className="mt-3">
            <summary className="cursor-pointer text-xs text-neutral-500 hover:text-neutral-700">
              查看结果摘要
            </summary>
            <div className="mt-2 rounded-md bg-neutral-50 p-3">
              <JsonViewer data={job.result_summary} />
            </div>
          </details>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-auto p-4">
        <h3 className="mb-3 text-sm font-semibold text-neutral-700">
          阶段时间线（{stream.events.length} 个事件）
        </h3>
        <JobTimeline events={stream.events} />

        {job.artifact_refs.length > 0 && (
          <div className="mt-6">
            <h3 className="mb-2 text-sm font-semibold text-neutral-700">
              中间产物
            </h3>
            <ArtifactList job={job} />
          </div>
        )}
      </div>
    </div>
  );
}

function JobMeta({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline gap-2">
      <dt className="text-xs text-neutral-400">{label}</dt>
      <dd className="tabular-nums text-neutral-700">{value}</dd>
    </div>
  );
}

function ArtifactList({ job }: { job: JobDetail }) {
  const [openRefId, setOpenRefId] = useState<string | null>(null);

  return (
    <ul className="space-y-1.5">
      {job.artifact_refs.map((ref) => (
        <li key={ref.ref_id}>
          <Button
            variant="outline"
            size="sm"
            className="w-full justify-start"
            onClick={() => setOpenRefId(ref.ref_id)}
          >
            <PackageOpen />
            {ref.filename}
            <Badge variant="default" className="ml-auto">
              {ref.kind}
            </Badge>
          </Button>

          <Dialog
            open={openRefId === ref.ref_id}
            onOpenChange={(open) => !open && setOpenRefId(null)}
          >
            <DialogContent className="max-w-2xl">
              <DialogHeader>
                <DialogTitle>{ref.filename}</DialogTitle>
              </DialogHeader>
              <ArtifactContent jobId={job.job_id} refId={ref.ref_id} />
            </DialogContent>
          </Dialog>
        </li>
      ))}
    </ul>
  );
}

function ArtifactContent({
  jobId,
  refId,
}: {
  jobId: string;
  refId: string;
}) {
  const query = useQuery({
    queryKey: ["artifact", jobId, refId],
    queryFn: () => fetchJobArtifact(jobId, refId),
  });

  if (query.isLoading) {
    return <Skeleton className="h-64 w-full" />;
  }

  if (query.isError || !query.data) {
    return (
      <div className="py-8 text-center text-sm text-neutral-400">
        产物读取失败（可能较大，请通过报告接口分页查看）
      </div>
    );
  }

  return (
    <div className="max-h-[60vh] overflow-auto rounded-md border border-neutral-200 p-3">
      <JsonViewer data={query.data.content} />
    </div>
  );
}
