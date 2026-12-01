import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest, ApiError, getAccessToken, setAccessToken } from "./client";

describe("apiRequest", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("解析错误包络并抛出 ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: { code: "job_not_found", message: "任务不存在" },
            request_id: "req-1",
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(apiRequest("/jobs/abc")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      code: "job_not_found",
      requestId: "req-1",
    });
  });

  it("携带访问令牌请求头", async () => {
    setAccessToken("my-token");

    await apiRequest("/jobs");

    const fetchMock = vi.mocked(fetch);

    const [, options] = fetchMock.mock.calls[0];
    const headers = options?.headers as Headers;

    expect(headers.get("X-Access-Token")).toBe("my-token");
  });

  it("未配置令牌时不携带请求头", async () => {
    await apiRequest("/jobs");

    const fetchMock = vi.mocked(fetch);
    const [, options] = fetchMock.mock.calls[0];
    const headers = options?.headers as Headers;

    expect(headers.get("X-Access-Token")).toBeNull();
  });

  it("JSON 请求自动设置 Content-Type", async () => {
    await apiRequest("/search", {
      method: "POST",
      body: JSON.stringify({ query: "q" }),
    });

    const fetchMock = vi.mocked(fetch);
    const [, options] = fetchMock.mock.calls[0];
    const headers = options?.headers as Headers;

    expect(headers.get("Content-Type")).toBe("application/json");
  });
});

describe("access token storage", () => {
  it("存取与清除令牌", () => {
    expect(getAccessToken()).toBeNull();

    setAccessToken("abc");
    expect(getAccessToken()).toBe("abc");

    setAccessToken(null);
    expect(getAccessToken()).toBeNull();
  });
});
