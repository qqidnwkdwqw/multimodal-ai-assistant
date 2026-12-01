import type { ErrorEnvelope } from "./types";

const BASE_URL = "/api/v1";

/** 访问令牌存储键（局域网模式使用）。 */
export const TOKEN_STORAGE_KEY = "web_access_token";

/** 读取本地保存的访问令牌。 */
export function getAccessToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

/** 保存访问令牌。 */
export function setAccessToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_STORAGE_KEY, token);
    else localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    /* 忽略存储不可用的场景 */
  }
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail?: unknown;
  readonly requestId?: string | null;

  constructor(status: number, envelope: ErrorEnvelope) {
    super(envelope.error.message);
    this.name = "ApiError";
    this.status = status;
    this.code = envelope.error.code;
    this.detail = envelope.error.detail;
    this.requestId = envelope.request_id;
  }
}

interface RequestOptions extends RequestInit {
  /** 携带 Idempotency-Key（上传/导入类操作）。 */
  idempotencyKey?: string;
}

/** 统一 API 请求封装：错误包络解析与访问令牌注入。 */
export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const headers = new Headers(options.headers);

  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const token = getAccessToken();

  if (token) {
    headers.set("X-Access-Token", token);
  }

  if (options.idempotencyKey) {
    headers.set("Idempotency-Key", options.idempotencyKey);
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers,
  });

  let payload: unknown = null;

  try {
    payload = await response.json();
  } catch {
    /* 空响应体 */
  }

  if (!response.ok) {
    const envelope = (payload ?? {
      error: {
        code: "network_error",
        message: `请求失败：HTTP ${response.status}`,
      },
    }) as ErrorEnvelope;

    throw new ApiError(response.status, envelope);
  }

  return payload as T;
}

/** 查询字符串构建。 */
export function buildQuery(
  params: Record<string, string | number | boolean | undefined | null>,
): string {
  const search = new URLSearchParams();

  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }

  const text = search.toString();
  return text ? `?${text}` : "";
}
