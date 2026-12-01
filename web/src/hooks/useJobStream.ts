import { useCallback, useEffect, useRef, useState } from "react";

import { fetchJobEvents } from "@/api/jobs";
import { connectJobStream } from "@/api/sse";
import type { JobStatus, StageEvent } from "@/api/types";

export interface JobStreamState {
  events: StageEvent[];
  status: JobStatus | null;
  connected: boolean;
  lastSequence: number;
}

/**
 * 订阅任务 SSE 实时事件流。
 *
 * 断线后自动重连：先用 REST 事件接口按 Last-Event-ID 语义补发
 * 遗漏事件，再重新建立 SSE 连接。
 */
export function useJobStream(jobId: string | null, initialEvents: StageEvent[] = []) {
  const [state, setState] = useState<JobStreamState>({
    events: initialEvents,
    status: null,
    connected: false,
    lastSequence: initialEvents.reduce(
      (max, event) => Math.max(max, event.sequence),
      0,
    ),
  });

  const eventsRef = useRef(state.events);
  const lastSequenceRef = useRef(state.lastSequence);
  const jobIdRef = useRef(jobId);
  jobIdRef.current = jobId;

  const appendEvent = useCallback((event: StageEvent) => {
    if (event.sequence <= lastSequenceRef.current) return;

    lastSequenceRef.current = event.sequence;

    eventsRef.current = [...eventsRef.current, event];

    setState((previous) => ({
      ...previous,
      events: eventsRef.current,
      lastSequence: lastSequenceRef.current,
    }));
  }, []);

  useEffect(() => {
    if (!jobId) {
      setState({
        events: [],
        status: null,
        connected: false,
        lastSequence: 0,
      });
      eventsRef.current = [];
      lastSequenceRef.current = 0;
      return;
    }

    let disposed = false;
    let connection: ReturnType<typeof connectJobStream> | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let closed = false;

    const connect = () => {
      if (disposed || closed) return;

      setState((previous) => ({ ...previous, connected: true }));

      connection = connectJobStream(
        jobId,
        {
          onEvent: (event) => appendEvent(event),
          onClosed: (status) => {
            closed = true;
            setState((previous) => ({
              ...previous,
              status: status as JobStatus,
              connected: false,
            }));
          },
          onError: () => {
            setState((previous) => ({ ...previous, connected: false }));

            // 断线重连：先用 REST 补发，再恢复 SSE。
            void (async () => {
              if (disposed || closed) return;

              try {
                const response = await fetchJobEvents(
                  jobId,
                  lastSequenceRef.current,
                );

                for (const event of response.items) {
                  appendEvent(event);
                }
              } catch {
                /* 补发失败时直接尝试重连 */
              }

              if (disposed || closed) return;

              reconnectTimer = setTimeout(connect, 1000);
            })();
          },
        },
        lastSequenceRef.current,
      );
    };

    connect();

    return () => {
      disposed = true;
      closed = true;

      if (connection) connection.close();

      if (reconnectTimer) clearTimeout(reconnectTimer);
    };
  }, [jobId, appendEvent]);

  return state;
}
