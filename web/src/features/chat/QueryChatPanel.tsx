import { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  FileSearch,
  Loader2,
  Plus,
  Send,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";

import { fetchRagResult } from "@/api/jobs";
import { askRag } from "@/api/search";
import {
  createSession,
  deleteSession,
  fetchSession,
  fetchSessions,
} from "@/api/rag";
import type {
  EvidenceItem,
  RagResult,
  RetrievalMethod,
  SessionDetail,
  StageEvent,
} from "@/api/types";
import { EvidenceCard } from "@/components/business/EvidenceCard";
import { EmptyState } from "@/components/business/EmptyState";
import { MarkdownView } from "@/components/business/MarkdownView";
import { StatusBadge } from "@/components/business/StatusBadge";
import { JobTimeline } from "@/components/business/JobTimeline";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import { useJobStream } from "@/hooks/useJobStream";
import { cn } from "@/lib/utils";
import { SearchParamPanel, type SearchParams } from "./SearchParamPanel";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  jobId?: string | null;
  ragResult?: RagResult | null;
}

/** 检索与问答面板：会话 + 对话 + 证据 + 阶段时间线。 */
export function QueryChatPanel() {
  const queryClient = useQueryClient();

  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [params, setParams] = useState<SearchParams>({
    method: "hybrid_rrf",
    topK: 5,
    candidateK: 20,
    rrfK: 60,
    maxContextChars: 4000,
    maxContextChunks: 5,
    documentIds: null,
    evaluateFaithfulness: false,
    evaluateAnswerRelevance: false,
  });
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [jobEvents, setJobEvents] = useState<StageEvent[]>([]);
  const [activeResult, setActiveResult] = useState<RagResult | null>(null);
  const [highlightEvidence, setHighlightEvidence] = useState<string | null>(
    null,
  );

  const evidencePanelRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const sessionsQuery = useQuery({
    queryKey: ["sessions"],
    queryFn: () => fetchSessions(),
  });

  const stream = useJobStream(activeJobId, jobEvents);

  // 会话消息加载。
  useEffect(() => {
    if (!activeSessionId) {
      setMessages([]);
      return;
    }

    let disposed = false;

    void fetchSession(activeSessionId)
      .then((session: SessionDetail) => {
        if (disposed) return;

        setMessages(
          session.messages.map((message) => ({
            role: message.role as "user" | "assistant",
            content: message.content,
            jobId: message.job_id,
            ragResult: null,
          })),
        );
      })
      .catch(() => {
        toast.error("会话加载失败");
      });

    return () => {
      disposed = true;
    };
  }, [activeSessionId]);

  // 实时任务完成后读取完整 RAG 结果。
  useEffect(() => {
    setJobEvents(stream.events);
  }, [stream.events]);

  const handleJobFinished = useCallback(
    async (jobId: string) => {
      try {
        const artifact = await fetchRagResult(jobId);
        const result = artifact.content as RagResult;

        setActiveResult(result);

        setMessages((previous) => {
          const index = previous.findIndex(
            (message) => message.jobId === jobId,
          );

          if (index === -1) return previous;

          const updated = [...previous];
          updated[index] = {
            ...updated[index],
            content: result.answer ?? updated[index].content,
            ragResult: result,
          };

          return updated;
        });

        void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      } catch {
        /* 产物读取失败不阻塞界面 */
      }
    },
    [queryClient],
  );

  useEffect(() => {
    if (stream.status && activeJobId) {
      const terminal = ["completed", "failed", "interrupted"].includes(
        stream.status,
      );

      if (terminal) {
        void handleJobFinished(activeJobId);
      }
    }
  }, [stream.status, activeJobId, handleJobFinished]);

  const askMutation = useMutation({
    mutationFn: ({
      query,
      sessionId,
    }: {
      query: string;
      sessionId: string | null;
    }) =>
      askRag({
        query,
        method: params.method as RetrievalMethod,
        top_k: params.topK,
        candidate_k: params.candidateK,
        rrf_k: params.rrfK,
        max_context_chars: params.maxContextChars,
        max_context_chunks: params.maxContextChunks,
        document_ids: params.documentIds,
        evaluate: {
          faithfulness: params.evaluateFaithfulness,
          answer_relevance: params.evaluateAnswerRelevance,
        },
        session_id: sessionId,
      }),
    onSuccess: (result, variables) => {
      setMessages((previous) => [
        ...previous,
        { role: "user", content: variables.query },
        {
          role: "assistant",
          content: "正在检索证据并生成回答…",
          jobId: result.job_id,
          ragResult: null,
        },
      ]);

      setJobEvents([]);
      setActiveJobId(result.job_id);
      setActiveResult(null);
      setHighlightEvidence(null);
    },
    onError: (error) => {
      toast.error(`提交问答失败：${error.message}`);
    },
  });

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, activeResult]);

  const handleSend = useCallback(() => {
    const query = input.trim();

    if (!query || askMutation.isPending) return;

    setInput("");
    askMutation.mutate({ query, sessionId: activeSessionId });
  }, [input, askMutation, activeSessionId]);

  const handleNewSession = useCallback(async () => {
    try {
      const session = await createSession();
      setActiveSessionId(session.session_id);
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
    } catch (error) {
      toast.error(
        `创建会话失败：${error instanceof Error ? error.message : error}`,
      );
    }
  }, [queryClient]);

  const handleDeleteSession = useCallback(
    async (sessionId: string) => {
      try {
        await deleteSession(sessionId);
        if (activeSessionId === sessionId) setActiveSessionId(null);
        void queryClient.invalidateQueries({ queryKey: ["sessions"] });
        toast.success("会话已删除");
      } catch (error) {
        toast.error(
          `删除会话失败：${error instanceof Error ? error.message : error}`,
        );
      }
    },
    [activeSessionId, queryClient],
  );

  const locateEvidence = useCallback((evidenceId: string) => {
    setHighlightEvidence(evidenceId);

    window.setTimeout(() => {
      document
        .getElementById(`evidence-${evidenceId}`)
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 50);
  }, []);

  const evidences: EvidenceItem[] = activeResult?.evidences ?? [];

  return (
    <div className="flex h-full min-h-0 gap-4">
      {/* 会话列表 */}
      <div className="flex w-56 shrink-0 flex-col rounded-lg border border-neutral-200 bg-white">
        <div className="flex items-center justify-between border-b border-neutral-200 p-3">
          <span className="text-sm font-semibold">会话</span>
          <Button
            variant="ghost"
            size="icon-sm"
            title="新建会话"
            onClick={() => void handleNewSession()}
          >
            <Plus />
          </Button>
        </div>

        <div className="min-h-0 flex-1 overflow-auto p-2">
          {sessionsQuery.data?.items.length === 0 && (
            <div className="py-6 text-center text-xs text-neutral-400">
              还没有会话
            </div>
          )}

          <ul className="space-y-1">
            {sessionsQuery.data?.items.map((session) => (
              <li key={session.session_id}>
                <div
                  className={cn(
                    "group flex cursor-pointer items-center gap-1 rounded-md px-2 py-1.5 text-sm transition-colors hover:bg-neutral-50",
                    activeSessionId === session.session_id &&
                      "bg-blue-50 text-blue-700",
                  )}
                  onClick={() => setActiveSessionId(session.session_id)}
                >
                  <span className="min-w-0 flex-1 truncate">
                    {session.title}
                  </span>
                  <span className="text-xs text-neutral-300">
                    {session.message_count}
                  </span>
                  <button
                    type="button"
                    className="hidden text-neutral-400 hover:text-red-500 group-hover:block"
                    title="删除会话"
                    onClick={(event) => {
                      event.stopPropagation();
                      void handleDeleteSession(session.session_id);
                    }}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* 对话区 */}
      <div className="flex min-w-0 flex-1 flex-col rounded-lg border border-neutral-200 bg-white">
        <div className="min-h-0 flex-1 overflow-auto p-4">
          {messages.length === 0 && !stream.events.length ? (
            <EmptyState
              icon={FileSearch}
              title="开始检索与问答"
              description="输入自然语言问题，系统将检索知识库证据并生成带引用的回答。"
            />
          ) : (
            <div className="space-y-4">
              {messages.map((message, index) => (
                <div
                  key={`${message.role}-${index}`}
                  className={cn(
                    "flex",
                    message.role === "user"
                      ? "justify-end"
                      : "justify-start",
                  )}
                >
                  <div
                    className={cn(
                      "max-w-[85%] rounded-lg px-4 py-2.5 text-sm",
                      message.role === "user"
                        ? "bg-accent text-white"
                        : "border border-neutral-200 bg-neutral-50",
                    )}
                  >
                    {message.role === "user" ? (
                      <p className="whitespace-pre-wrap">{message.content}</p>
                    ) : message.ragResult ? (
                      <MarkdownView
                        content={message.ragResult.answer ?? message.content}
                        onCitationClick={locateEvidence}
                      />
                    ) : (
                      <div className="flex items-center gap-2 text-neutral-500">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        {message.content}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {/* 生成中的阶段时间线 */}
              {stream.events.length > 0 && (
                <div className="rounded-md border border-neutral-200 p-3">
                  <div className="mb-2 flex items-center gap-2 text-xs font-medium text-neutral-500">
                    生成任务阶段
                    {stream.status === "running" && (
                      <Loader2 className="h-3 w-3 animate-spin text-blue-500" />
                    )}
                  </div>
                  <JobTimeline events={stream.events} />
                </div>
              )}

              {/* 评估结果摘要 */}
              {activeResult?.faithfulness_evaluation && (
                <EvaluationSummaryBlock
                  title="忠实度评估"
                  data={activeResult.faithfulness_evaluation}
                />
              )}

              {activeResult?.answer_relevance_evaluation && (
                <EvaluationSummaryBlock
                  title="回答相关性评估"
                  data={activeResult.answer_relevance_evaluation}
                />
              )}

              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* 输入区 */}
        <div className="border-t border-neutral-200 p-3">
          <SearchParamPanel
            value={params}
            onChange={setParams}
          />

          <div className="mt-2 flex items-end gap-2">
            <Textarea
              className="min-h-[52px] resize-none"
              placeholder="输入问题，例如：操作系统有哪些主要功能？"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  handleSend();
                }
              }}
            />
            <Button
              className="shrink-0"
              disabled={!input.trim() || askMutation.isPending}
              onClick={handleSend}
            >
              {askMutation.isPending ? (
                <Loader2 className="animate-spin" />
              ) : (
                <Send />
              )}
              发送
            </Button>
          </div>
        </div>
      </div>

      {/* 证据面板 */}
      <div
        ref={evidencePanelRef}
        className="flex w-80 shrink-0 flex-col rounded-lg border border-neutral-200 bg-white"
      >
        <div className="border-b border-neutral-200 p-3 text-sm font-semibold">
          证据面板
          {evidences.length > 0 && (
            <span className="ml-2 text-xs font-normal text-neutral-400">
              {evidences.length} 条证据
            </span>
          )}
        </div>

        <div className="min-h-0 flex-1 space-y-2 overflow-auto p-3">
          {evidences.length === 0 ? (
            <div className="py-10 text-center text-xs text-neutral-400">
              回答生成后，这里展示被引用的证据来源
            </div>
          ) : (
            evidences.map((evidence) => (
              <EvidenceCard
                key={evidence.evidence_id}
                evidence={evidence}
                highlighted={highlightEvidence === evidence.evidence_id}
                onLocate={(target) => {
                  setHighlightEvidence(target.evidence_id);
                  window.setTimeout(() => {
                    document
                      .getElementById(`evidence-${target.evidence_id}`)
                      ?.scrollIntoView({
                        behavior: "smooth",
                        block: "start",
                      });
                  }, 50);
                }}
              />
            ))
          )}
        </div>
      </div>
    </div>
  );
}

function EvaluationSummaryBlock({
  title,
  data,
}: {
  title: string;
  data: Record<string, unknown>;
}) {
  if (data.status === "skipped") {
    return (
      <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-700">
        {title}：已跳过（{String(data.reason ?? "未配置评估模型")}）
      </div>
    );
  }

  return (
    <div className="rounded-md border border-teal-200 bg-teal-50/60 p-3 text-xs text-teal-800">
      <div className="flex items-center gap-2 font-medium">
        {title}
        <StatusBadge status={String(data.status)} />
        {data.faithfulness_score != null && (
          <span className="tabular-nums">
            得分 {Number(data.faithfulness_score).toFixed(4)}
          </span>
        )}
        {data.answer_relevance_score != null && (
          <span className="tabular-nums">
            得分 {Number(data.answer_relevance_score).toFixed(4)}
            （原始 {String(data.raw_score)}/{String(data.max_score)}）
          </span>
        )}
      </div>
      {data.reason != null && (
        <div className="mt-1 text-teal-700">{String(data.reason)}</div>
      )}
    </div>
  );
}
