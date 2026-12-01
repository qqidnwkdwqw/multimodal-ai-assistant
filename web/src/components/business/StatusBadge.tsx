import { Badge } from "@/components/ui/badge";
import type { JobStatus } from "@/api/types";

const STATUS_META: Record<
  string,
  { label: string; variant: "green" | "amber" | "red" | "blue" | "default" }
> = {
  queued: { label: "排队中", variant: "default" },
  running: { label: "运行中", variant: "blue" },
  completed: { label: "已完成", variant: "green" },
  failed: { label: "失败", variant: "red" },
  cancelled: { label: "已取消", variant: "amber" },
  interrupted: { label: "已中断", variant: "amber" },
  skipped: { label: "已跳过", variant: "amber" },
  started: { label: "进行中", variant: "blue" },
  progress: { label: "进行中", variant: "blue" },
};

/** 任务/阶段状态徽章（未知状态使用原始值，保证可扩展）。 */
export function StatusBadge({ status }: { status: string }) {
  const meta = STATUS_META[status] ?? {
    label: status,
    variant: "default" as const,
  };

  return <Badge variant={meta.variant}>{meta.label}</Badge>;
}

/** 任务类型中文标签。 */
export function taskTypeLabel(taskType: string): string {
  const labels: Record<string, string> = {
    document_import: "文档导入",
    document_batch_import: "批量导入",
    directory_import: "目录导入",
    search: "检索",
    rag_ask: "RAG 问答",
    rag_evaluate: "回答评估",
    retrieval_eval: "检索评估",
    retrieval_compare: "检索方法对比",
    rag_batch_eval: "RAG 批量实验",
    registry_sync: "注册库同步",
  };

  return labels[taskType] ?? taskType;
}

export function isJobStatus(value: string): value is JobStatus {
  return [
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
    "interrupted",
  ].includes(value);
}
