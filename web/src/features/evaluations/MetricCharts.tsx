import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

/** 检索指标对比柱状图（数据必须来自真实报告）。 */
export function RetrievalMetricChart({
  perMethod,
}: {
  perMethod: Record<
    string,
    { overall_metrics?: Record<string, number | null> }
  >;
}) {
  const metricKeys = ["recall@5", "mrr", "ndcg@5"];

  const data = metricKeys.map((metric) => {
    const row: Record<string, string | number> = { metric };

    for (const [method, report] of Object.entries(perMethod)) {
      row[method] = report.overall_metrics?.[metric] ?? 0;
    }

    return row;
  });

  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
        <XAxis dataKey="metric" tick={{ fontSize: 12 }} />
        <YAxis domain={[0, 1]} tick={{ fontSize: 12 }} />
        <Tooltip
          formatter={(value) => Number(value).toFixed(4)}
          contentStyle={{ fontSize: 12 }}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="bge" fill="#93c5fd" radius={[4, 4, 0, 0]} />
        <Bar dataKey="bm25" fill="#2563eb" radius={[4, 4, 0, 0]} />
        <Bar
          dataKey="hybrid_rrf"
          fill="#0d9488"
          radius={[4, 4, 0, 0]}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** RAG 批量实验得分对比柱状图。 */
export function RagScoreChart({
  perMethod,
}: {
  perMethod: Record<
    string,
    {
      faithfulness?: {
        macro_average_score?: number | null;
      } | null;
      answer_relevance?: {
        average_score?: number | null;
      } | null;
    }
  >;
}) {
  const data = Object.entries(perMethod).map(([method, summary]) => ({
    method,
    忠实度: summary.faithfulness?.macro_average_score ?? 0,
    相关性: summary.answer_relevance?.average_score ?? 0,
  }));

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
        <XAxis dataKey="method" tick={{ fontSize: 12 }} />
        <YAxis domain={[0, 1]} tick={{ fontSize: 12 }} />
        <Tooltip
          formatter={(value) => Number(value).toFixed(4)}
          contentStyle={{ fontSize: 12 }}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="忠实度" fill="#2563eb" radius={[4, 4, 0, 0]} />
        <Bar dataKey="相关性" fill="#0d9488" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
