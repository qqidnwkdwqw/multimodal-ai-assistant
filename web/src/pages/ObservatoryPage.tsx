import { useSearchParams } from "react-router-dom";

import type { JobSummary } from "@/api/types";
import { JobDetailView } from "@/features/observability/JobDetailView";
import { JobListPanel } from "@/features/observability/JobListPanel";
import { EmptyState } from "@/components/business/EmptyState";
import { Activity } from "lucide-react";
import { useState } from "react";

/** 运行观测中心：全局任务列表 + 实时阶段时间线。 */
export function ObservatoryPage() {
  const [searchParams] = useSearchParams();
  const [selected, setSelected] = useState<JobSummary | null>(null);

  const urlJobId = searchParams.get("job");

  const activeJobId = urlJobId ?? selected?.job_id ?? null;

  const handleSelect = (job: JobSummary) => {
    setSelected(job);

    // 同步 URL，便于刷新后恢复。
    const next = new URLSearchParams(searchParams);
    next.set("job", job.job_id);
    window.history.replaceState(
      null,
      "",
      `${window.location.pathname}?${next.toString()}`,
    );
  };

  return (
    <div className="flex h-full">
      <div className="w-full border-r border-neutral-200 bg-white p-4 lg:w-[480px] lg:shrink-0">
        <h1 className="mb-3 text-lg font-semibold">运行观测</h1>
        <JobListPanel onSelect={handleSelect} selectedJobId={activeJobId} />
      </div>

      <div className="hidden min-w-0 flex-1 lg:block">
        {activeJobId ? (
          <JobDetailView jobId={activeJobId} />
        ) : (
          <div className="flex h-full items-center justify-center">
            <EmptyState
              icon={Activity}
              title="选择任务查看执行详情"
              description="阶段时间线、真实耗时、输入输出摘要与中间产物。"
            />
          </div>
        )}
      </div>
    </div>
  );
}
