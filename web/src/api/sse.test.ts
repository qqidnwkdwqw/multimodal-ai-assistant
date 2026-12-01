import { describe, expect, it } from "vitest";

import { parseSseFrame } from "./sse";

describe("parseSseFrame", () => {
  it("解析 stage_event 帧", () => {
    const event = {
      sequence: 1,
      event_id: "e1",
      job_id: "j1",
      trace_id: "t1",
      stage_instance_id: null,
      parent_stage_instance_id: null,
      stage_name: "retrieval",
      event_type: "completed",
      status: "completed",
      started_at: null,
      finished_at: null,
      duration_ms: null,
      input_summary: null,
      output_summary: { result_count: 3 },
      metrics: null,
      artifact_refs: null,
      error: null,
      created_at: "2026-01-01T00:00:00+00:00",
    };

    const payload = parseSseFrame(
      `data: ${JSON.stringify({ type: "stage_event", event })}`,
    );

    expect(payload).toEqual({ type: "stage_event", event });
  });

  it("解析 job_closed 帧", () => {
    const payload = parseSseFrame(
      'data: {"type": "job_closed", "job_id": "abc", "status": "completed"}',
    );

    expect(payload).toEqual({
      type: "job_closed",
      job_id: "abc",
      status: "completed",
    });
  });

  it("忽略心跳与空帧", () => {
    expect(parseSseFrame(": ping")).toBeNull();
    expect(parseSseFrame("")).toBeNull();
  });

  it("忽略未知负载类型", () => {
    expect(parseSseFrame('data: {"type": "unknown"}')).toBeNull();
  });

  it("忽略非法 JSON", () => {
    expect(parseSseFrame("data: not-json")).toBeNull();
  });

  it("支持多行 data 拼接", () => {
    const payload = parseSseFrame(
      'data: {"type": "job_closed",\ndata: "job_id": "x", "status": "failed"}',
    );

    expect(payload).toEqual({
      type: "job_closed",
      job_id: "x",
      status: "failed",
    });
  });
});
