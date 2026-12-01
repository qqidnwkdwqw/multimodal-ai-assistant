import { Badge } from "@/components/ui/badge";

/** 分数徽章：数值 + 可选的原始分数类型标签。 */
export function ScoreBadge({
  score,
  label,
  digits = 4,
}: {
  score: number | null | undefined;
  label?: string;
  digits?: number;
}) {
  if (score == null) {
    return <Badge variant="default">—</Badge>;
  }

  const variant =
    score >= 0.8 ? "green" : score >= 0.5 ? "teal" : "amber";

  return (
    <Badge variant={variant}>
      {label ? `${label} ` : ""}
      {score.toFixed(digits)}
    </Badge>
  );
}
