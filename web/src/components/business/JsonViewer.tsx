import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

/** 轻量 JSON 查看器：折叠对象、展开查看，避免整块大文本。 */
export function JsonViewer({
  data,
  maxDepth = 3,
}: {
  data: unknown;
  maxDepth?: number;
}) {
  const [expanded, setExpanded] = useState(true);

  if (data == null) {
    return <span className="text-neutral-400">null</span>;
  }

  if (typeof data !== "object") {
    return (
      <span className="break-all font-mono text-neutral-700">
        {JSON.stringify(data)}
      </span>
    );
  }

  const entries = Array.isArray(data)
    ? data.map((value, index) => [String(index), value] as const)
    : Object.entries(data);

  if (entries.length > 24) {
    // 大对象先摘要，需要时再展开。
    return (
      <pre className="max-h-48 overflow-auto rounded bg-white p-2 font-mono text-neutral-700">
        {JSON.stringify(data, null, 2)}
      </pre>
    );
  }

  return (
    <div className="font-mono text-xs">
      <button
        type="button"
        className="mb-1 flex items-center gap-1 text-neutral-500 hover:text-neutral-700"
        onClick={() => setExpanded((value) => !value)}
      >
        {expanded ? (
          <ChevronDown className="h-3 w-3" />
        ) : (
          <ChevronRight className="h-3 w-3" />
        )}
        {Array.isArray(data)
          ? `Array(${entries.length})`
          : `Object(${entries.length})`}
      </button>

      {expanded && (
        <div className="space-y-0.5 border-l border-neutral-200 pl-3">
          {entries.map(([key, value]) => (
            <div key={key} className="flex flex-wrap gap-x-2">
              <span className="text-blue-700">{key}</span>
              <span className="text-neutral-400">:</span>
              {value != null && typeof value === "object" ? (
                <JsonViewer data={value} maxDepth={maxDepth - 1} />
              ) : (
                <span className="break-all text-neutral-700">
                  {JSON.stringify(value)}
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
