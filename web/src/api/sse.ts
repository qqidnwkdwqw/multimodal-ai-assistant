import { getAccessToken } from "./client";
import type { StageEvent } from "./types";

/** SSE 消息负载。 */
export type SsePayload =
  | { type: "stage_event"; event: StageEvent }
  | { type: "job_closed"; job_id: string; status: string };

export interface SseConnection {
  /** 停止监听（关闭连接）。 */
  close: () => void;
}

export interface SseCallbacks {
  onEvent: (event: StageEvent) => void;
  onClosed: (status: string) => void;
  onError?: (error: Error) => void;
}

/**
 * 基于 fetch + ReadableStream 的 SSE 客户端。
 *
 * 浏览器原生 EventSource 不支持自定义 Authorization 请求头，
 * 因此用 fetch 实现，令牌通过 X-Access-Token 头传递，
 * 绝不把访问令牌放入 URL。
 */
export function connectJobStream(
  jobId: string,
  callbacks: SseCallbacks,
  afterSequence = 0,
): SseConnection {
  const controller = new AbortController();
  let closed = false;

  const headers: Record<string, string> = {
    Accept: "text/event-stream",
  };

  const token = getAccessToken();

  if (token) {
    headers["X-Access-Token"] = token;
  }

  async function run() {
    try {
      const response = await fetch(
        `/api/v1/jobs/${jobId}/stream?after=${afterSequence}`,
        {
          headers,
          signal: controller.signal,
        },
      );

      if (!response.ok || !response.body) {
        throw new Error(`SSE 连接失败：HTTP ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (!closed) {
        const { done, value } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          const payload = parseSseFrame(frame);

          if (!payload) continue;

          if (payload.type === "stage_event") {
            callbacks.onEvent(payload.event);
          } else if (payload.type === "job_closed") {
            callbacks.onClosed(payload.status);
            return;
          }
        }
      }
    } catch (error) {
      if (!closed && error instanceof Error && error.name !== "AbortError") {
        callbacks.onError?.(error);
      }
    }
  }

  void run();

  return {
    close() {
      closed = true;
      controller.abort();
    },
  };
}

/** 解析单个 SSE 帧。 */
export function parseSseFrame(frame: string): SsePayload | null {
  const dataLines = frame
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart());

  if (dataLines.length === 0) return null;

  try {
    const payload = JSON.parse(dataLines.join("\n")) as SsePayload;

    if (payload.type === "stage_event" || payload.type === "job_closed") {
      return payload;
    }

    return null;
  } catch {
    return null;
  }
}
