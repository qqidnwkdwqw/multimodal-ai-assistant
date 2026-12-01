import { useQuery } from "@tanstack/react-query";
import { Settings2 } from "lucide-react";

import { fetchDocuments } from "@/api/documents";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

export interface SearchParams {
  method: "bge" | "bm25" | "hybrid_rrf";
  topK: number;
  candidateK: number;
  rrfK: number;
  maxContextChars: number;
  maxContextChunks: number;
  documentIds: string[] | null;
  evaluateFaithfulness: boolean;
  evaluateAnswerRelevance: boolean;
}

/** 检索与上下文参数面板：方法、Top-K、文档范围与评估开关。 */
export function SearchParamPanel({
  value,
  onChange,
}: {
  value: SearchParams;
  onChange: (params: SearchParams) => void;
}) {
  const documentsQuery = useQuery({
    queryKey: ["documents", 0],
    queryFn: () => fetchDocuments({ offset: 0, limit: 200 }),
  });

  const documents = documentsQuery.data?.items ?? [];

  const update = <K extends keyof SearchParams>(
    key: K,
    next: SearchParams[K],
  ) => {
    onChange({ ...value, [key]: next });
  };

  const toggleDocument = (documentId: string) => {
    const current = value.documentIds ?? [];

    if (current.includes(documentId)) {
      const next = current.filter((id) => id !== documentId);
      update("documentIds", next.length > 0 ? next : null);
    } else {
      update("documentIds", [...current, documentId]);
    }
  };

  const methodLabel = {
    bge: "BGE 语义",
    bm25: "BM25 关键词",
    hybrid_rrf: "Hybrid 混合",
  }[value.method];

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm">
          <Settings2 />
          {methodLabel} · Top-{value.topK}
          {value.documentIds && value.documentIds.length > 0 && (
            <Badge variant="blue">
              文档范围 {value.documentIds.length}
            </Badge>
          )}
          {(value.evaluateFaithfulness || value.evaluateAnswerRelevance) && (
            <Badge variant="teal">评估</Badge>
          )}
        </Button>
      </PopoverTrigger>

      <PopoverContent className="w-96 space-y-3">
        <div className="space-y-1.5">
          <Label>检索方法</Label>
          <Select
            value={value.method}
            onValueChange={(next) =>
              update("method", next as SearchParams["method"])
            }
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="bge">BGE 语义检索</SelectItem>
              <SelectItem value="bm25">BM25 关键词检索</SelectItem>
              <SelectItem value="hybrid_rrf">Hybrid（RRF 融合）</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <NumberField
            label="Top-K"
            value={value.topK}
            min={1}
            max={100}
            onChange={(next) => update("topK", next)}
          />
          <NumberField
            label="候选数"
            value={value.candidateK}
            min={1}
            max={200}
            onChange={(next) => update("candidateK", next)}
          />
          <NumberField
            label="RRF-K"
            value={value.rrfK}
            min={1}
            max={1000}
            onChange={(next) => update("rrfK", next)}
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <NumberField
            label="上下文字符"
            value={value.maxContextChars}
            min={100}
            max={100000}
            step={100}
            onChange={(next) => update("maxContextChars", next)}
          />
          <NumberField
            label="最大证据数"
            value={value.maxContextChunks}
            min={1}
            max={50}
            onChange={(next) => update("maxContextChunks", next)}
          />
        </div>

        <div className="space-y-1.5">
          <Label>文档范围（不选 = 全部文档）</Label>
          <div className="flex max-h-32 flex-wrap gap-1 overflow-auto">
            {documents.length === 0 && (
              <span className="text-xs text-neutral-400">
                知识库暂无文档
              </span>
            )}
            {documents.map((document) => {
              const selected = value.documentIds?.includes(
                document.document_id,
              );

              return (
                <button
                  key={document.document_id}
                  type="button"
                  className={
                    selected
                      ? "cursor-pointer rounded border border-blue-300 bg-blue-50 px-2 py-0.5 text-xs text-blue-700"
                      : "cursor-pointer rounded border border-neutral-200 px-2 py-0.5 text-xs text-neutral-600 hover:bg-neutral-50"
                  }
                  title={document.original_filename}
                  onClick={() => toggleDocument(document.document_id)}
                >
                  {document.original_filename.slice(0, 18)}
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-1.5">
          <Label>回答质量评估（调用独立评估模型）</Label>
          <div className="flex gap-2">
            <ToggleCheck
              label="忠实度"
              checked={value.evaluateFaithfulness}
              onChange={(next) => update("evaluateFaithfulness", next)}
            />
            <ToggleCheck
              label="相关性"
              checked={value.evaluateAnswerRelevance}
              onChange={(next) => update("evaluateAnswerRelevance", next)}
            />
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}

function NumberField({
  label,
  value,
  min,
  max,
  step = 1,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
}) {
  return (
    <div className="space-y-1">
      <Label className="text-xs">{label}</Label>
      <Input
        type="number"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => {
          const next = Number(event.target.value);

          if (Number.isFinite(next) && next >= min && next <= max) {
            onChange(next);
          }
        }}
      />
    </div>
  );
}

function ToggleCheck({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-1.5 text-sm">
      <input
        type="checkbox"
        className="h-4 w-4 accent-blue-600"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      {label}
    </label>
  );
}
