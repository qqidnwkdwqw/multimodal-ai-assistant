import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

export type TimeRangeKey = "1h" | "24h" | "7d" | "all";

const PRESETS: { key: TimeRangeKey; label: string }[] = [
  { key: "1h", label: "最近 1 小时" },
  { key: "24h", label: "最近 24 小时" },
  { key: "7d", label: "最近 7 天" },
  { key: "all", label: "全部" },
];

/** 时间范围快速筛选（返回 ISO 起点，供任务列表过滤）。 */
export function timeRangeStart(key: TimeRangeKey): string | undefined {
  if (key === "all") return undefined;

  const hours = key === "1h" ? 1 : key === "24h" ? 24 : 7 * 24;

  return new Date(Date.now() - hours * 3600 * 1000).toISOString();
}

export function TimeRangeFilter({
  value,
  onChange,
}: {
  value: TimeRangeKey;
  onChange: (key: TimeRangeKey) => void;
}) {
  return (
    <Tabs value={value} onValueChange={(key) => onChange(key as TimeRangeKey)}>
      <TabsList>
        {PRESETS.map((preset) => (
          <TabsTrigger key={preset.key} value={preset.key}>
            {preset.label}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  );
}
