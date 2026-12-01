import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import type { ColumnDef } from "@tanstack/react-table";
import { Eye, FileText, Search, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { deleteDocument, fetchDocuments } from "@/api/documents";
import type { DocumentSummary } from "@/api/types";
import { DataTable } from "@/components/business/DataTable";
import { EmptyState } from "@/components/business/EmptyState";
import { ErrorState } from "@/components/business/ErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { formatTime } from "@/lib/utils";

const PAGE_SIZE = 20;

/** 文档列表：搜索、排序、分页、详情与删除。 */
export function DocumentBrowser({
  onOpenDetail,
}: {
  onOpenDetail: (document: DocumentSummary) => void;
}) {
  const [page, setPage] = useState(0);
  const [search, setSearch] = useState("");
  const [toDelete, setToDelete] = useState<DocumentSummary | null>(null);

  const queryClient = useQueryClient();

  const query = useQuery({
    queryKey: ["documents", page],
    queryFn: () =>
      fetchDocuments({ offset: page * PAGE_SIZE, limit: PAGE_SIZE }),
  });

  const deleteMutation = useMutation({
    mutationFn: (documentId: string) => deleteDocument(documentId),
    onSuccess: () => {
      toast.success("文档已删除");
      setToDelete(null);
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
      void queryClient.invalidateQueries({ queryKey: ["status"] });
    },
    onError: (error) => {
      toast.error(`删除失败：${error.message}`);
    },
  });

  const columns = useMemo<ColumnDef<DocumentSummary, unknown>[]>(
    () => [
      {
        accessorKey: "original_filename",
        header: "文件名",
        cell: ({ row }) => (
          <span
            className="inline-flex max-w-72 items-center gap-1.5 truncate font-medium"
            title={row.original.original_filename}
          >
            <FileText className="h-3.5 w-3.5 shrink-0 text-neutral-400" />
            {row.original.original_filename}
          </span>
        ),
      },
      {
        accessorKey: "page_count",
        header: "页数",
        cell: ({ row }) => (
          <span className="tabular-nums text-neutral-600">
            {row.original.page_count}
          </span>
        ),
      },
      {
        accessorKey: "chunk_count",
        header: "块数",
        cell: ({ row }) => (
          <span className="tabular-nums text-neutral-600">
            {row.original.chunk_count}
          </span>
        ),
      },
      {
        accessorKey: "status",
        header: "状态",
        cell: ({ row }) => (
          <Badge variant="green">{row.original.status}</Badge>
        ),
      },
      {
        accessorKey: "imported_at",
        header: "导入时间",
        cell: ({ row }) => (
          <span className="text-neutral-500">
            {formatTime(row.original.imported_at)}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            <Button
              variant="ghost"
              size="icon-sm"
              title="查看详情"
              onClick={(event) => {
                event.stopPropagation();
                onOpenDetail(row.original);
              }}
            >
              <Eye />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              className="text-red-500 hover:text-red-600"
              title="删除文档"
              onClick={(event) => {
                event.stopPropagation();
                setToDelete(row.original);
              }}
            >
              <Trash2 />
            </Button>
          </div>
        ),
      },
    ],
    [onOpenDetail],
  );

  const documents = query.data?.items ?? [];
  const total = query.data?.total ?? 0;

  const filtered = search
    ? documents.filter((document) =>
        document.original_filename
          .toLowerCase()
          .includes(search.toLowerCase()),
      )
    : documents;

  return (
    <div className="flex h-full flex-col gap-3">
      <div className="relative">
        <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-neutral-400" />
        <Input
          className="w-72 pl-8"
          placeholder="按文件名搜索…"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>

      <div className="min-h-0 flex-1 overflow-auto rounded-lg border border-neutral-200 bg-white">
        {query.isLoading ? (
          <div className="py-16 text-center text-sm text-neutral-400">
            加载中…
          </div>
        ) : query.isError ? (
          <ErrorState
            message={String(query.error)}
            onRetry={() => void query.refetch()}
          />
        ) : filtered.length === 0 ? (
          <EmptyState
            title="知识库还没有文档"
            description="上传 PDF 后即可开始检索与问答。"
          />
        ) : (
          <DataTable
            columns={columns}
            data={filtered}
            total={total}
            pageIndex={page}
            pageSize={PAGE_SIZE}
            onPageChange={setPage}
            onRowClick={onOpenDetail}
          />
        )}
      </div>

      <Dialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>删除文档</DialogTitle>
            <DialogDescription>
              将删除「{toDelete?.original_filename}」的原始 PDF、
              全部处理产物与登记记录，此操作不可恢复。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setToDelete(null)}>
              取消
            </Button>
            <Button
              variant="destructive"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (toDelete) {
                  deleteMutation.mutate(toDelete.document_id);
                }
              }}
            >
              确认删除
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
