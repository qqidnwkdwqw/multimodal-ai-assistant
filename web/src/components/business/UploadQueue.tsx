import { X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface UploadQueueItem {
  id: string;
  filename: string;
  size: number;
  status: "pending" | "uploading" | "done" | "error";
  jobId?: string;
  error?: string;
}

/** 上传队列：逐文件状态展示。 */
export function UploadQueue({
  items,
  onRemove,
}: {
  items: UploadQueueItem[];
  onRemove?: (id: string) => void;
}) {
  if (items.length === 0) return null;

  return (
    <ul className="space-y-1.5">
      {items.map((item) => (
        <li
          key={item.id}
          className="flex items-center gap-2 rounded-md border border-neutral-200 bg-white px-3 py-2 text-sm"
        >
          <span
            className={cn(
              "max-w-64 truncate font-medium",
              item.status === "error"
                ? "text-red-600"
                : "text-neutral-700",
            )}
            title={item.filename}
          >
            {item.filename}
          </span>

          <span className="text-xs text-neutral-400">
            {(item.size / 1024).toFixed(0)} KB
          </span>

          <span className="ml-auto">
            <UploadStatusBadge item={item} />
          </span>

          {onRemove && item.status !== "uploading" && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => onRemove(item.id)}
              aria-label="移除文件"
            >
              <X />
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}

function UploadStatusBadge({ item }: { item: UploadQueueItem }) {
  switch (item.status) {
    case "pending":
      return <Badge variant="default">等待上传</Badge>;
    case "uploading":
      return <Badge variant="blue">上传中</Badge>;
    case "done":
      return <Badge variant="green">已提交</Badge>;
    case "error":
      return (
        <Badge variant="red" title={item.error}>
          失败
        </Badge>
      );
  }
}
