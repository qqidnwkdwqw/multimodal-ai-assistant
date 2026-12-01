import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";

/** 解析回答中的 [E1] 引用，渲染为可点击的引用标记。 */
const CITATION_PATTERN = /\[(E\d+)\]/g;

function splitByCitations(text: string) {
  const parts: { type: "text" | "citation"; value: string }[] = [];
  let lastIndex = 0;

  for (const match of text.matchAll(CITATION_PATTERN)) {
    if (match.index === undefined) continue;

    if (match.index > lastIndex) {
      parts.push({
        type: "text",
        value: text.slice(lastIndex, match.index),
      });
    }

    parts.push({ type: "citation", value: match[1] });
    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < text.length) {
    parts.push({ type: "text", value: text.slice(lastIndex) });
  }

  return parts;
}

/**
 * Markdown 渲染器：回答正文渲染 + [E1] 引用高亮。
 * 引用点击后触发 onCitationClick（定位右侧证据面板）。
 */
export function MarkdownView({
  content,
  onCitationClick,
  className,
}: {
  content: string;
  onCitationClick?: (evidenceId: string) => void;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "prose-sm max-w-none text-sm leading-relaxed text-neutral-800",
        className,
      )}
    >
      {onCitationClick ? (
        <p className="whitespace-pre-wrap">
          {splitByCitations(content).map((part, index) =>
            part.type === "citation" ? (
              <button
                key={`${part.value}-${index}`}
                type="button"
                className="mx-0.5 inline-flex cursor-pointer items-center rounded bg-blue-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-100"
                onClick={() => onCitationClick(part.value)}
                title={`查看证据 ${part.value}`}
              >
                [{part.value}]
              </button>
            ) : (
              <span key={`text-${index}`}>{part.value}</span>
            ),
          )}
        </p>
      ) : (
        <ReactMarkdown remarkPlugins={[remarkGfm]}>
          {content}
        </ReactMarkdown>
      )}
    </div>
  );
}
