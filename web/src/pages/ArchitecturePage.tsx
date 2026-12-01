import { ArchitectureGraph } from "@/features/architecture/ArchitectureGraph";

/** 模块架构：三层交互图。 */
export function ArchitecturePage() {
  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-3">
        <h1 className="text-lg font-semibold">模块架构</h1>
        <p className="text-sm text-neutral-400">
          前端功能模块 → Web API 层 → AI 核心层；点击节点查看职责与接口。
        </p>
      </div>
      <div className="min-h-0 flex-1">
        <ArchitectureGraph />
      </div>
    </div>
  );
}
