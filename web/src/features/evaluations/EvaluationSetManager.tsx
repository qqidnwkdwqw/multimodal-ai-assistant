import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";

import {
  deleteDataset,
  fetchDataset,
  fetchDatasets,
  uploadDataset,
} from "@/api/evaluations";
import type { DatasetMeta } from "@/api/types";
import { EmptyState } from "@/components/business/EmptyState";
import { ErrorState } from "@/components/business/ErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DrawerContent,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";

/** 数据集管理：列表、上传校验、预览与删除。 */
export function EvaluationSetManager() {
  const queryClient = useQueryClient();
  const [previewName, setPreviewName] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const query = useQuery({
    queryKey: ["datasets"],
    queryFn: () => fetchDatasets(),
  });

  const uploadMutation = useMutation({
    mutationFn: ({ name, content }: { name: string; content: unknown }) =>
      uploadDataset(name, content),
    onSuccess: (result) => {
      toast.success(`数据集已上传（${result.question_count} 道题）`);
      setNewName("");
      void queryClient.invalidateQueries({ queryKey: ["datasets"] });
    },
    onError: (error) => {
      toast.error(`数据集校验失败：${error.message}`);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (name: string) => deleteDataset(name),
    onSuccess: () => {
      toast.success("数据集已删除");
      void queryClient.invalidateQueries({ queryKey: ["datasets"] });
    },
    onError: (error) => {
      toast.error(`删除失败：${error.message}`);
    },
  });

  const handleFile = async (file: File) => {
    try {
      const content = JSON.parse(await file.text()) as unknown;

      if (!newName.trim()) {
        toast.error("请先填写数据集名称");
        return;
      }

      uploadMutation.mutate({ name: newName.trim(), content });
    } catch {
      toast.error("JSON 解析失败，请检查文件格式");
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Input
          className="w-64"
          placeholder="数据集名称（如 my_eval.json）"
          value={newName}
          onChange={(event) => setNewName(event.target.value)}
        />
        <Button
          variant="outline"
          disabled={uploadMutation.isPending}
          onClick={() => fileInputRef.current?.click()}
        >
          <Upload />
          上传 JSON 数据集
        </Button>
        <input
          ref={fileInputRef}
          type="file"
          accept="application/json"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void handleFile(file);
            event.target.value = "";
          }}
        />
      </div>

      {query.isLoading ? (
        <div className="space-y-2">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : query.isError ? (
        <ErrorState
          message={String(query.error)}
          onRetry={() => void query.refetch()}
        />
      ) : (query.data?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="暂无评估数据集"
          description="上传符合三级相关性标注格式的评估集 JSON。"
        />
      ) : (
        <ul className="space-y-1.5">
          {query.data?.items.map((dataset) => (
            <DatasetRow
              key={dataset.name}
              dataset={dataset}
              onPreview={() => setPreviewName(dataset.name)}
              onDelete={() => deleteMutation.mutate(dataset.name)}
              deleting={deleteMutation.isPending}
            />
          ))}
        </ul>
      )}

      <Dialog
        open={previewName !== null}
        onOpenChange={(open) => !open && setPreviewName(null)}
      >
        {previewName && (
          <DatasetPreview name={previewName} />
        )}
      </Dialog>
    </div>
  );
}

function DatasetRow({
  dataset,
  onPreview,
  onDelete,
  deleting,
}: {
  dataset: DatasetMeta;
  onPreview: () => void;
  onDelete: () => void;
  deleting: boolean;
}) {
  return (
    <li className="flex items-center gap-3 rounded-md border border-neutral-200 bg-white px-3 py-2.5">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate font-medium">{dataset.name}</span>
          <Badge variant={dataset.source === "web" ? "teal" : "default"}>
            {dataset.source === "web" ? "Web 上传" : "本地"}
          </Badge>
        </div>
        <div className="text-xs text-neutral-400">
          {dataset.dataset_name ?? "未命名"} ·{" "}
          {dataset.question_count ?? "?"} 道题
          {dataset.dataset_version
            ? ` · v${dataset.dataset_version}`
            : ""}
        </div>
      </div>

      <Button variant="ghost" size="sm" onClick={onPreview}>
        <Eye />
        预览
      </Button>

      {dataset.source === "web" && (
        <Button
          variant="ghost"
          size="sm"
          className="text-red-500 hover:text-red-600"
          disabled={deleting}
          onClick={onDelete}
        >
          <Trash2 />
          删除
        </Button>
      )}
    </li>
  );
}

function DatasetPreview({ name }: { name: string }) {
  const query = useQuery({
    queryKey: ["dataset", name],
    queryFn: () => fetchDataset(name, 0, 20),
  });

  if (query.isLoading) {
    return (
      <DialogContent>
        <Skeleton className="h-64 w-full" />
      </DialogContent>
    );
  }

  const data = query.data;

  return (
    <DialogContent className="max-w-2xl">
      <DialogHeader>
        <DialogTitle>{data?.meta.dataset_name ?? name}</DialogTitle>
        <DialogDescription>
          {data?.total ?? 0} 道题 · 三级相关性标注
          {data?.meta.categories &&
            ` · 分类：${Object.values(data.meta.categories).join("、")}`}
        </DialogDescription>
      </DialogHeader>

      <div className="max-h-[60vh] space-y-2 overflow-auto">
        {data?.items.map((item) => (
          <div
            key={item.query_id}
            className="rounded-md border border-neutral-200 p-3 text-sm"
          >
            <div className="flex items-center gap-2">
              <code className="font-mono text-xs text-neutral-400">
                {item.query_id}
              </code>
              {item.category && (
                <Badge variant="default">{item.category}</Badge>
              )}
            </div>
            <p className="mt-1">{item.query}</p>
            <div className="mt-1 text-xs text-neutral-400">
              {Object.entries(item.relevant_chunks)
                .slice(0, 3)
                .map(([chunkId, grade]) => `${chunkId}（${grade} 级）`)
                .join(" · ")}
              {Object.keys(item.relevant_chunks).length > 3 && " …"}
            </div>
          </div>
        ))}
      </div>
    </DialogContent>
  );
}
