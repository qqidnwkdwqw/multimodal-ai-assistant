import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Loader2 } from "lucide-react";
import { toast } from "sonner";

import {
  fetchDatasets,
  runRagBatch,
  runRetrievalCompare,
  runRetrievalEval,
  type RagBatchOptions,
} from "@/api/evaluations";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useJobStream } from "@/hooks/useJobStream";

/** 实验运行表单：检索评估 / 方法对比 / RAG 批量实验。 */
export function ExperimentRunnerForm() {
  const queryClient = useQueryClient();

  const [mode, setMode] = useState<"eval" | "compare" | "rag_batch">(
    "compare",
  );
  const [dataset, setDataset] = useState("");
  const [topK, setTopK] = useState(5);
  const [candidateK, setCandidateK] = useState(20);
  const [rrfK, setRrfK] = useState(60);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);

  const stream = useJobStream(activeJobId);

  const datasetsQuery = useQuery({
    queryKey: ["datasets"],
    queryFn: () => fetchDatasets(),
  });

  const runMutation = useMutation({
    mutationFn: async () => {
      if (!dataset) throw new Error("请选择评估数据集");

      switch (mode) {
        case "eval":
          return runRetrievalEval(dataset, topK);
        case "compare":
          return runRetrievalCompare(dataset, {
            topK,
            candidateK,
            rrfK,
          });
        case "rag_batch": {
          const options: RagBatchOptions = {
            methods: ["bm25", "bge", "hybrid_rrf"],
            topK,
            candidateK,
            rrfK,
          };
          return runRagBatch(dataset, options);
        }
      }
    },
    onSuccess: (result) => {
      setActiveJobId(result.job_id);
      toast.success("实验任务已提交，可在运行观测查看进度");
    },
    onError: (error) => {
      toast.error(`实验提交失败：${error.message}`);
    },
  });

  if (stream.status && ["completed", "failed"].includes(stream.status)) {
    if (stream.status === "completed") {
      toast.success("实验完成，报告已生成");
    } else {
      toast.error("实验失败，请查看运行观测中的错误详情");
    }

    setActiveJobId(null);
    void queryClient.invalidateQueries({ queryKey: ["reports"] });
  }

  return (
    <div className="space-y-4 rounded-lg border border-neutral-200 bg-white p-4">
      <div className="flex items-center gap-2">
        <FlaskConical className="h-4 w-4 text-teal-600" />
        <span className="text-sm font-semibold">运行实验</span>
      </div>

      <Tabs
        value={mode}
        onValueChange={(value) => setMode(value as typeof mode)}
      >
        <TabsList>
          <TabsTrigger value="compare">检索方法对比</TabsTrigger>
          <TabsTrigger value="eval">BGE 检索评估</TabsTrigger>
          <TabsTrigger value="rag_batch">RAG 批量实验</TabsTrigger>
        </TabsList>
      </Tabs>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label>评估数据集</Label>
          <Select value={dataset} onValueChange={setDataset}>
            <SelectTrigger>
              <SelectValue placeholder="选择数据集" />
            </SelectTrigger>
            <SelectContent>
              {datasetsQuery.data?.items.map((item) => (
                <SelectItem key={item.name} value={item.name}>
                  {item.name}（{item.question_count} 题）
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <NumberInput
            label="Top-K"
            value={topK}
            onChange={setTopK}
          />
          <NumberInput
            label="候选数"
            value={candidateK}
            onChange={setCandidateK}
          />
          <NumberInput label="RRF-K" value={rrfK} onChange={setRrfK} />
        </div>
      </div>

      {mode === "rag_batch" && (
        <div className="rounded-md bg-amber-50 p-3 text-xs text-amber-700">
          RAG 批量实验将对全部题目 × 3 种检索方法执行真实 LLM
          问答与双评估，耗时较长且产生 API 费用；支持断点续跑，
          中途重启可通过运行观测查看进度。
        </div>
      )}

      <div className="flex items-center gap-3">
        <Button
          onClick={() => runMutation.mutate()}
          disabled={runMutation.isPending || !dataset}
        >
          {runMutation.isPending ? (
            <Loader2 className="animate-spin" />
          ) : (
            <FlaskConical />
          )}
          开始实验
        </Button>

        {stream.status === "running" && (
          <span className="text-xs text-blue-600">
            实验运行中 · {stream.events.length} 个事件 ·
            最新：
            {stream.events[stream.events.length - 1]?.stage_name}
          </span>
        )}
      </div>
    </div>
  );
}

function NumberInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
}) {
  return (
    <div className="space-y-1.5">
      <Label className="text-xs">{label}</Label>
      <Input
        type="number"
        min={1}
        value={value}
        onChange={(event) => {
          const next = Number(event.target.value);
          if (Number.isFinite(next) && next >= 1) onChange(next);
        }}
      />
    </div>
  );
}
