import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Background,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  useReactFlow,
  type Node,
  type Edge,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Layers, Search } from "lucide-react";

import { fetchModuleGraph } from "@/api/system";
import type { ModuleNode } from "@/api/types";
import { ErrorState } from "@/components/business/ErrorState";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const LAYER_COLORS: Record<string, string> = {
  frontend: "border-blue-300 bg-blue-50",
  web_api: "border-teal-300 bg-teal-50",
  ai_core: "border-neutral-300 bg-white",
};

const LAYER_LABELS: Record<string, string> = {
  frontend: "前端功能模块",
  web_api: "Web API 层",
  ai_core: "AI 核心层",
};

function ModuleNodeCard({ data }: NodeProps) {
  const module = data.module as ModuleNode;

  return (
    <div
      className={cn(
        "w-52 rounded-md border-2 bg-white p-2.5 text-left shadow-sm",
        LAYER_COLORS[module.layer] ?? "border-neutral-300",
      )}
    >
      <Handle type="target" position={Position.Top} className="!h-2 !w-2" />
      <div className="text-xs font-semibold leading-tight">
        {module.name}
      </div>
      <div className="mt-0.5 line-clamp-2 text-[11px] leading-snug text-neutral-500">
        {module.description}
      </div>
      <Handle
        type="source"
        position={Position.Bottom}
        className="!h-2 !w-2"
      />
    </div>
  );
}

const nodeTypes = { module: ModuleNodeCard };

/** 节点数据变化后重新适配视口。

    挂载时容器尺寸可能尚未稳定（fitView 过早执行会把最左列节点
    平移出画布），因此在数据就绪后延时重新 fitView。
 */
function useFlowFit(revision: number) {
  const instanceRef = useRef<ReturnType<typeof useReactFlow> | null>(null);

  const handleInit = useCallback(
    (instance: ReturnType<typeof useReactFlow>) => {
      instanceRef.current = instance;

      // 容器在布局稳定前尺寸不可靠：延时 + 二次兜底适配。
      for (const delay of [60, 500]) {
        window.setTimeout(() => {
          void instance.fitView({ padding: 0.2, duration: 200 });
        }, delay);
      }
    },
    [],
  );

  useEffect(() => {
    if (!instanceRef.current || revision === 0) return;

    const timer = window.setTimeout(() => {
      void instanceRef.current?.fitView({
        padding: 0.2,
        duration: 200,
      });
    }, 60);

    return () => window.clearTimeout(timer);
  }, [revision]);

  return handleInit;
}

/** 模块架构图：三层布局、拖拽缩放、搜索与详情面板。 */
export function ArchitectureGraph() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  const query = useQuery({
    queryKey: ["module-graph"],
    queryFn: () => fetchModuleGraph(),
  });

  const { nodes, edges, modules } = useMemo(() => {
    if (!query.data) return { nodes: [], edges: [], modules: [] };

    const modules = query.data.nodes.filter((module) =>
      search
        ? module.name.toLowerCase().includes(search.toLowerCase()) ||
          module.id.includes(search.toLowerCase())
        : true,
    );

    const visibleIds = new Set(modules.map((module) => module.id));

    const filteredEdges = query.data.edges.filter(
      (edge) =>
        visibleIds.has(edge.source) && visibleIds.has(edge.target),
    );

    const layerOrder: Record<string, number> = {
      frontend: 0,
      web_api: 1,
      ai_core: 2,
    };

    // 按层分行布局：前端在上，AI 核心在下。
    const byLayer = new Map<string, ModuleNode[]>();

    for (const module of modules) {
      const list = byLayer.get(module.layer) ?? [];
      list.push(module);
      byLayer.set(module.layer, list);
    }

    const flowNodes: Node[] = [];
    let y = 0;

    for (const [layer, layerModules] of [...byLayer.entries()].sort(
      ([a], [b]) => layerOrder[a] - layerOrder[b],
    )) {
      const xStep = 240;

      layerModules.forEach((module, index) => {
        flowNodes.push({
          id: module.id,
          type: "module",
          position: {
            x: 60 + index * xStep,
            y,
          },
          data: { module },
        });
      });

      y += 220;
    }

    const flowEdges: Edge[] = filteredEdges.map((edge, index) => ({
      id: `e-${index}-${edge.source}-${edge.target}`,
      source: edge.source,
      target: edge.target,
      label: edge.label,
      animated: false,
      style: { stroke: "#a3a3a3" },
      labelStyle: { fontSize: 10, fill: "#737373" },
    }));

    return { nodes: flowNodes, edges: flowEdges, modules };
  }, [query.data, search]);

  const selected = query.data?.nodes.find(
    (module) => module.id === selectedId,
  );

  const handleFlowInit = useFlowFit(nodes.length);

  if (query.isLoading) {
    return <Skeleton className="h-full w-full" />;
  }

  if (query.isError) {
    return (
      <ErrorState
        message={String(query.error)}
        onRetry={() => void query.refetch()}
      />
    );
  }

  return (
    <div className="flex h-full min-h-0 gap-3">
      <div className="relative min-w-0 flex-1 overflow-hidden rounded-lg border border-neutral-200 bg-white">
        <div className="absolute left-3 top-3 z-10 flex items-center gap-2">
          <Search className="h-3.5 w-3.5 text-neutral-400" />
          <Input
            className="h-8 w-56 bg-white/95"
            placeholder="搜索模块…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>

        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          minZoom={0.1}
          onInit={handleFlowInit}
          onNodeClick={(_, node) => setSelectedId(node.id)}
          proOptions={{ hideAttribution: true }}
        >
          <Background gap={16} color="#f5f5f5" />
          <MiniMap
            pannable
            zoomable
            nodeColor={(node) => {
              const module = (node.data as { module?: ModuleNode })?.module;

              if (!module) return "#e5e5e5";

              if (module.layer === "frontend") return "#bfdbfe";
              if (module.layer === "web_api") return "#99f6e4";
              return "#e5e5e5";
            }}
          />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      {/* 详情面板 */}
      <div className="w-80 shrink-0 overflow-auto rounded-lg border border-neutral-200 bg-white p-4">
        {selected ? (
          <ModuleDetail module={selected} />
        ) : (
          <div className="py-10 text-center text-xs text-neutral-400">
            点击节点查看模块职责与接口
          </div>
        )}
      </div>
    </div>
  );
}

function ModuleDetail({ module }: { module: ModuleNode }) {
  return (
    <div className="space-y-3 text-sm">
      <div>
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-teal-600" />
          <span className="text-base font-semibold">{module.name}</span>
        </div>
        <div className="mt-1 text-xs text-neutral-400">
          {LAYER_LABELS[module.layer] ?? module.layer} · {module.id}
        </div>
      </div>

      <p className="text-neutral-600">{module.description}</p>

      <div>
        <h4 className="mb-1 text-xs font-semibold uppercase text-neutral-400">
          关键接口
        </h4>
        <ul className="space-y-1">
          {module.interfaces.map((iface) => (
            <li key={iface}>
              <code className="rounded bg-neutral-100 px-1.5 py-0.5 font-mono text-xs">
                {iface}
              </code>
            </li>
          ))}
        </ul>
      </div>

      <div>
        <h4 className="mb-1 text-xs font-semibold uppercase text-neutral-400">
          依赖模块
        </h4>
        <ul className="space-y-0.5 text-xs text-neutral-600">
          {module.depends_on.length === 0 && (
            <li className="text-neutral-300">无</li>
          )}
          {module.depends_on.map((dependency) => (
            <li key={dependency}>
              <code className="font-mono">{dependency}</code>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
