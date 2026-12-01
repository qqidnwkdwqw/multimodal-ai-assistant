import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { fetchChunks, fetchDocument } from "@/api/documents";
import type { ChunkItem, DocumentSummary } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DrawerContent,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { formatTime } from "@/lib/utils";

const PAGE_SIZE = 20;

/** 文档详情抽屉：元数据 + 分块分页浏览。 */
export function DocumentDetailDrawer({
  document,
  open,
  onOpenChange,
}: {
  document: DocumentSummary | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [page, setPage] = useState(0);

  const detailQuery = useQuery({
    queryKey: ["document", document?.document_id],
    queryFn: () => fetchDocument(document!.document_id),
    enabled: open && document !== null,
  });

  const chunksQuery = useQuery({
    queryKey: ["chunks", document?.document_id, page],
    queryFn: () =>
      fetchChunks(document!.document_id, page * PAGE_SIZE, PAGE_SIZE),
    enabled: open && document !== null,
  });

  const detail = detailQuery.data ?? document;
  const chunks = chunksQuery.data;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DrawerContent>
      <DialogHeader>
        <DialogTitle className="max-w-full truncate">
          {detail?.original_filename ?? "文档详情"}
        </DialogTitle>
        <DialogDescription>
          文本块溯源浏览 · 点击块可查看页码定位
        </DialogDescription>
      </DialogHeader>

      {detail && (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-1.5 rounded-md bg-neutral-50 p-3 text-sm">
          <MetaItem label="文档 ID" value={detail.document_id} mono />
          <MetaItem label="导入时间" value={formatTime(detail.imported_at)} />
          <MetaItem label="页数" value={String(detail.page_count)} />
          <MetaItem label="文本块数" value={String(detail.chunk_count)} />
          <MetaItem
            label="分块设置"
            value={`${String(detail.settings.chunk_size ?? "—")} 字符 / ${
              detail.settings.overlap ?? "—"
            } 重叠`}
          />
          <MetaItem
            label="SHA-256"
            value={detail.sha256.slice(0, 16) + "…"}
            mono
          />
        </dl>
      )}

      <div className="min-h-0 flex-1 space-y-2 overflow-auto">
        <div className="text-sm font-medium text-neutral-700">
          文本块（共 {chunks?.total ?? 0} 个）
        </div>

        {chunksQuery.isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 5 }).map((_, index) => (
              <Skeleton key={index} className="h-20 w-full" />
            ))}
          </div>
        ) : (
          <ChunkList
            items={chunks?.items ?? []}
            total={chunks?.total ?? 0}
            page={page}
            onPageChange={setPage}
          />
        )}
      </div>
      </DrawerContent>
    </Dialog>
  );
}

function MetaItem({
  label,
  value,
  mono,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div>
      <dt className="text-xs text-neutral-400">{label}</dt>
      <dd
        className={
          mono
            ? "break-all font-mono text-xs text-neutral-700"
            : "text-neutral-700"
        }
        title={value}
      >
        {value}
      </dd>
    </div>
  );
}

function ChunkList({
  items,
  total,
  page,
  onPageChange,
}: {
  items: ChunkItem[];
  total: number;
  page: number;
  onPageChange: (page: number) => void;
}) {
  const pageCount = Math.max(Math.ceil(total / PAGE_SIZE), 1);

  return (
    <div className="space-y-2">
      {items.map((chunk) => (
        <div
          key={chunk.chunk_id}
          className="rounded-md border border-neutral-200 bg-white p-3 text-sm"
        >
          <div className="mb-1.5 flex items-center gap-2 text-xs text-neutral-400">
            <code className="font-mono">{chunk.chunk_id}</code>
            {chunk.page_number != null && (
              <Badge variant="default">第 {chunk.page_number} 页</Badge>
            )}
            <span className="ml-auto">{chunk.char_count} 字符</span>
          </div>
          <p className="whitespace-pre-wrap leading-relaxed text-neutral-800">
            {chunk.text}
          </p>
        </div>
      ))}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-center gap-2 pt-1 text-xs text-neutral-500">
          <Button
            variant="outline"
            size="icon-sm"
            disabled={page === 0}
            onClick={() => onPageChange(page - 1)}
          >
            <ChevronLeft />
          </Button>
          第 {page + 1} / {pageCount} 页
          <Button
            variant="outline"
            size="icon-sm"
            disabled={page >= pageCount - 1}
            onClick={() => onPageChange(page + 1)}
          >
            <ChevronRight />
          </Button>
        </div>
      )}
    </div>
  );
}
