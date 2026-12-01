import { useCallback, useRef, useState } from "react";
import { FileUp } from "lucide-react";

import { cn } from "@/lib/utils";

/** 拖拽上传区域：点击选择或拖入 PDF 文件。 */
export function UploadDropzone({
  onFiles,
  disabled,
  multiple = true,
}: {
  onFiles: (files: File[]) => void;
  disabled?: boolean;
  multiple?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      setDragging(false);

      if (disabled) return;

      const files = Array.from(event.dataTransfer.files).filter((file) =>
        file.name.toLowerCase().endsWith(".pdf"),
      );

      if (files.length > 0) onFiles(files);
    },
    [disabled, onFiles],
  );

  return (
    <div
      role="button"
      tabIndex={0}
      className={cn(
        "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed border-neutral-300 bg-white px-6 py-10 text-center transition-colors",
        dragging && "border-blue-400 bg-blue-50/60",
        disabled && "pointer-events-none opacity-50",
      )}
      onClick={() => !disabled && inputRef.current?.click()}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          inputRef.current?.click();
        }
      }}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
    >
      <div className="rounded-full bg-blue-50 p-3 text-blue-600">
        <FileUp className="h-6 w-6" />
      </div>
      <div className="text-sm font-medium text-neutral-700">
        拖拽 PDF 文件到这里，或点击选择
      </div>
      <div className="text-xs text-neutral-400">
        {multiple
          ? "支持多文件批量上传 · 自动重复检测"
          : "单个文件 · 自动重复检测"}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        multiple={multiple}
        className="hidden"
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          if (files.length > 0) onFiles(files);
          event.target.value = "";
        }}
      />
    </div>
  );
}
