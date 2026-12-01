import { FileText } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import type { EvidenceItem } from "@/api/types";
import { cn } from "@/lib/utils";

/** 证据卡片：来源、页码、分数与正文。 */
export function EvidenceCard({
  evidence,
  highlighted = false,
  onLocate,
}: {
  evidence: EvidenceItem;
  highlighted?: boolean;
  onLocate?: (evidence: EvidenceItem) => void;
}) {
  return (
    <div
      id={`evidence-${evidence.evidence_id}`}
      className={cn(
        "rounded-md border bg-white p-3 text-sm transition-colors",
        highlighted
          ? "border-blue-300 bg-blue-50/50"
          : "border-neutral-200",
      )}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs text-neutral-500">
        <span className="inline-flex items-center gap-1 font-mono font-semibold text-blue-700">
          [证据 {evidence.evidence_id}]
        </span>

        <span className="inline-flex max-w-48 items-center gap-1 truncate">
          <FileText className="h-3 w-3" />
          {evidence.document_filename}
        </span>

        {evidence.page_number != null && (
          <Badge variant="default">
            第 {evidence.page_number} 页
          </Badge>
        )}

        {evidence.score != null && (
          <span className="tabular-nums text-neutral-400">
            {evidence.score.toFixed(4)}
          </span>
        )}

        {onLocate && (
          <button
            type="button"
            className="ml-auto cursor-pointer text-blue-600 hover:underline"
            onClick={() => onLocate(evidence)}
          >
            定位原文
          </button>
        )}
      </div>

      <Separator className="my-2" />

      <p className="whitespace-pre-wrap leading-relaxed text-neutral-800">
        {evidence.text}
      </p>
    </div>
  );
}
