import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { KeyRound, Lock, Network, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { fetchSystemConfig } from "@/api/system";
import { getAccessToken, setAccessToken } from "@/api/client";
import { ErrorState } from "@/components/business/ErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";

/** 系统设置：NLP 冻结配置与 Web 配置只读展示，令牌本地管理。 */
export function SettingsPage() {
  const [tokenInput, setTokenInput] = useState(getAccessToken() ?? "");

  const query = useQuery({
    queryKey: ["config"],
    queryFn: () => fetchSystemConfig(),
  });

  if (query.isLoading) {
    return (
      <div className="mx-auto max-w-4xl space-y-4 p-6">
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return (
      <div className="p-6">
        <ErrorState
          message={String(query.error)}
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }

  const config = query.data;
  const nlp = config.nlp_config;
  const web = config.web_config as Record<string, unknown>;

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <div>
        <h1 className="text-lg font-semibold">系统设置</h1>
        <p className="text-sm text-neutral-400">
          NLP 配置为冻结默认值（只读）；Web 配置来自 WEB_* 环境变量。
        </p>
      </div>

      {/* NLP 配置 */}
      <ConfigSection title="NLP 核心配置" description="src/config.py 的冻结默认配置（修改需改代码后重启）">
        <ConfigGrid
          entries={[
            ["Embedding 模型", String(nlp.embedding?.model_name ?? "—")],
            ["运行设备", String(nlp.embedding?.device ?? "—")],
            ["向量化批大小", String(nlp.embedding?.batch_size ?? "—")],
            ["分块大小", `${String(nlp.chunking?.chunk_size ?? "—")} 字符`],
            ["分块重叠", `${String(nlp.chunking?.overlap ?? "—")} 字符`],
            ["默认检索方法", String(nlp.retrieval?.method ?? "—")],
            ["默认 Top-K", String(nlp.retrieval?.top_k ?? "—")],
            ["混合检索候选数", String(nlp.retrieval?.candidate_k ?? "—")],
            ["RRF 平滑参数", String(nlp.retrieval?.rrf_k ?? "—")],
            ["BM25 k1 / b", `${String(nlp.retrieval?.bm25_k1 ?? "—")} / ${String(nlp.retrieval?.bm25_b ?? "—")}`],
            ["上下文最大字符", String(nlp.context?.max_chars ?? "—")],
            ["上下文最大证据数", String(nlp.context?.max_chunks ?? "—")],
          ]}
        />
      </ConfigSection>

      {/* LLM 服务状态 */}
      <ConfigSection title="LLM 服务" description="只显示是否已配置，绝不展示密钥原文">
        <div className="space-y-2">
          {Object.entries(config.llm_services).map(([key, service]) => (
            <div
              key={key}
              className="flex items-center gap-3 rounded-md border border-neutral-200 p-3"
            >
              <KeyRound className="h-4 w-4 text-neutral-400" />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium capitalize">
                  {key === "generation" ? "生成模型（DeepSeek）" : "评估模型（OpenAI 兼容）"}
                </div>
                <div className="font-mono text-xs text-neutral-400">
                  {service.api_key_env}
                  {service.model ? ` · ${service.model}` : ""}
                </div>
              </div>
              <Badge variant={service.configured ? "green" : "amber"}>
                {service.configured ? "已配置" : "未配置"}
              </Badge>
            </div>
          ))}
        </div>
      </ConfigSection>

      {/* Web 配置 */}
      <ConfigSection title="Web 服务配置" description="来自 WEB_* 环境变量（修改 .env 后重启生效）">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Badge variant={web.lan_mode ? "teal" : "default"}>
            <Network className="h-3 w-3" />
            {web.lan_mode ? "局域网模式" : "本地模式"}（{String(web.host)}:{String(web.port)}）
          </Badge>
          <Badge variant={web.auth_enabled ? "green" : "amber"}>
            <Lock className="h-3 w-3" />
            {web.auth_enabled ? "访问令牌已启用" : "未启用访问令牌（建议局域网模式开启）"}
          </Badge>
          <Badge variant="default">
            <ShieldCheck className="h-3 w-3" />
            上传限制 {String(web.max_upload_mb)} MB / {String(web.max_upload_files)} 个 / {String(web.max_pdf_pages)} 页
          </Badge>
        </div>

        <ConfigGrid
          entries={[
            ["AI 任务线程池", String(web.ai_workers ?? "—")],
            ["跨域来源", String((web.cors_origins as string[]).join(", ") || "仅同源")],
            ["目录导入白名单", String((web.allowed_import_dirs as string[]).join("; ") || "未启用")],
            ["观测数据库", config.paths.observability_db ?? "—"],
            ["上传暂存目录", config.paths.upload_root ?? "—"],
          ]}
        />
      </ConfigSection>

      {/* 访问令牌管理 */}
      <ConfigSection title="浏览器访问令牌" description="局域网模式下由服务端校验；保存在浏览器本地，不进入 URL">
        <div className="flex items-end gap-2">
          <div className="flex-1 space-y-1.5">
            <Label htmlFor="access-token">当前访问令牌</Label>
            <Input
              id="access-token"
              type="password"
              value={tokenInput}
              placeholder="粘贴服务端 WEB_ACCESS_TOKEN"
              onChange={(event) => setTokenInput(event.target.value)}
            />
          </div>
          <Button
            variant="outline"
            onClick={() => {
              setAccessToken(tokenInput.trim() || null);
              toast.success(tokenInput.trim() ? "令牌已保存" : "令牌已清除");
            }}
          >
            保存
          </Button>
        </div>
      </ConfigSection>
    </div>
  );
}

function ConfigSection({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-lg border border-neutral-200 bg-white p-5">
      <h2 className="text-sm font-semibold">{title}</h2>
      <p className="mb-3 text-xs text-neutral-400">{description}</p>
      {children}
    </section>
  );
}

function ConfigGrid({ entries }: { entries: [string, string][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
      {entries.map(([label, value]) => (
        <div key={label} className="flex items-baseline justify-between gap-2">
          <dt className="shrink-0 text-neutral-400">{label}</dt>
          <dd className="truncate text-right font-mono text-xs text-neutral-700" title={value}>
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
