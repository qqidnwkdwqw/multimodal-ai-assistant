import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { StageEvent } from "@/api/types";
import { groupEvents, JobTimeline } from "./JobTimeline";

function makeEvent(overrides: Partial<StageEvent>): StageEvent {
  return {
    sequence: 1,
    event_id: "e1",
    job_id: "j1",
    trace_id: "t1",
    stage_instance_id: null,
    parent_stage_instance_id: null,
    stage_name: "parse",
    event_type: "started",
    status: "running",
    started_at: "2026-01-01T00:00:00+00:00",
    finished_at: null,
    duration_ms: null,
    input_summary: null,
    output_summary: null,
    metrics: null,
    artifact_refs: null,
    error: null,
    created_at: "2026-01-01T00:00:00+00:00",
    ...overrides,
  };
}

describe("groupEvents", () => {
  it("按实例与阶段聚合，保留真实耗时", () => {
    const events = [
      makeEvent({
        sequence: 1,
        stage_name: "parse",
        event_type: "started",
      }),
      makeEvent({
        sequence: 2,
        stage_name: "parse",
        event_type: "completed",
        duration_ms: 42,
        output_summary: { page_count: 3 },
      }),
      makeEvent({
        sequence: 3,
        stage_name: "parse",
        event_type: "started",
        stage_instance_id: "b.pdf",
      }),
      makeEvent({
        sequence: 4,
        stage_name: "parse",
        event_type: "completed",
        stage_instance_id: "b.pdf",
        duration_ms: 7,
      }),
    ];

    const groups = groupEvents(events);

    expect(groups).toHaveLength(2);

    const plain = groups.find((group) => group.instanceId === null)!;
    const batched = groups.find(
      (group) => group.instanceId === "b.pdf",
    )!;

    expect(plain.durationMs).toBe(42);
    expect(batched.durationMs).toBe(7);
    expect(batched.finalEventType).toBe("completed");
  });

  it("未知阶段名正常聚合展示", () => {
    const groups = groupEvents([
      makeEvent({ stage_name: "future_stage", event_type: "completed" }),
    ]);

    expect(groups[0].stageName).toBe("future_stage");
  });
});

describe("JobTimeline", () => {
  it("渲染阶段、耗时与实例标识", () => {
    const events = [
      makeEvent({
        sequence: 1,
        stage_name: "retrieval",
        event_type: "started",
      }),
      makeEvent({
        sequence: 2,
        stage_name: "retrieval",
        event_type: "completed",
        duration_ms: 1234,
        output_summary: { result_count: 5 },
      }),
    ];

    render(<JobTimeline events={events} />);

    expect(screen.getByText("retrieval")).toBeInTheDocument();
    expect(screen.getByText("1.23 s")).toBeInTheDocument();
  });

  it("无事件时显示占位提示", () => {
    render(<JobTimeline events={[]} />);

    expect(screen.getByText("暂无阶段事件")).toBeInTheDocument();
  });

  it("点击阶段展开输出摘要", () => {
    const events = [
      makeEvent({
        sequence: 1,
        stage_name: "chunk",
        event_type: "completed",
        output_summary: { chunk_count: 9 },
      }),
    ];

    render(<JobTimeline events={events} />);

    // 展开前摘要隐藏，点击后显示。
    const toggle = screen.getByText("chunk");
    fireEvent.click(toggle);

    expect(screen.getByText("输出摘要")).toBeInTheDocument();
    expect(screen.getByText("9")).toBeInTheDocument();
  });
});
