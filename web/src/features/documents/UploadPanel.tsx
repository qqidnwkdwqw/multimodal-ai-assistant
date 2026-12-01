import { useCallback, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { uploadDocumentsBatch } from "@/api/documents";
import { UploadDropzone } from "@/components/business/UploadDropzone";
import {
  UploadQueue,
  type UploadQueueItem,
} from "@/components/business/UploadQueue";
import { Button } from "@/components/ui/button";
import { useJobStream } from "@/hooks/useJobStream";

interface PendingUpload extends UploadQueueItem {
  file: File;
}

/** 上传面板：拖拽 → 队列 → 批量提交 → 实时导入进度。 */
export function UploadPanel() {
  const queryClient = useQueryClient();

  const [items, setItems] = useState<PendingUpload[]>([]);
  const [batchJobId, setBatchJobId] = useState<string | null>(null);
  const idCounter = useRef(0);

  // 实时跟踪批量导入任务；结束时刷新文档列表。
  const stream = useJobStream(batchJobId);

  const handleFiles = useCallback((files: File[]) => {
    const newItems: PendingUpload[] = files.map((file) => ({
      id: `upload-${Date.now()}-${idCounter.current++}`,
      filename: file.name,
      size: file.size,
      status: "pending",
      file,
    }));

    setItems((previous) => [...previous, ...newItems]);
  }, []);

  const pendingFiles = items.filter((item) => item.status === "pending");

  const submit = useCallback(async () => {
    if (pendingFiles.length === 0) {
      toast.error("没有待上传的文件");
      return;
    }

    const ids = pendingFiles.map((item) => item.id);
    const files = pendingFiles.map((item) => item.file);

    setItems((previous) =>
      previous.map((item) =>
        ids.includes(item.id) ? { ...item, status: "uploading" } : item,
      ),
    );

    try {
      const result = await uploadDocumentsBatch(files);

      setItems((previous) =>
        previous.map((item) =>
          ids.includes(item.id)
            ? { ...item, status: "done", jobId: result.job_id }
            : item,
        ),
      );

      setBatchJobId(result.job_id);

      toast.success(`已提交 ${files.length} 个文件的导入任务`);
    } catch (error) {
      const message = error instanceof Error ? error.message : "上传失败";

      setItems((previous) =>
        previous.map((item) =>
          ids.includes(item.id)
            ? { ...item, status: "error", error: message }
            : item,
        ),
      );

      toast.error(message);
    }
  }, [pendingFiles]);

  // 批量任务结束时刷新列表。
  if (stream.status === "completed" && batchJobId) {
    void queryClient.invalidateQueries({ queryKey: ["documents"] });
    void queryClient.invalidateQueries({ queryKey: ["status"] });
    toast.success("批量导入完成");
    setBatchJobId(null);
  }

  const removeItem = useCallback((id: string) => {
    setItems((previous) => previous.filter((item) => item.id !== id));
  }, []);

  return (
    <div className="space-y-4">
      <UploadDropzone onFiles={handleFiles} multiple />

      <UploadQueue items={items} onRemove={removeItem} />

      {pendingFiles.length > 0 && (
        <div className="flex items-center justify-end gap-2">
          <span className="text-xs text-neutral-400">
            {pendingFiles.length} 个文件待上传
          </span>
          <Button onClick={() => void submit()}>开始导入</Button>
        </div>
      )}

      {stream.status === "running" && (
        <div className="rounded-md border border-blue-200 bg-blue-50 p-3 text-xs text-blue-700">
          导入进行中 · {stream.events.length} 个阶段事件已实时记录，
          可在「运行观测」查看详细时间线。
        </div>
      )}
    </div>
  );
}
