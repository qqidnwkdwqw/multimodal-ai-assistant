import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChunkListResponse, DocumentSummary } from "@/api/types";
import { DocumentDetailDrawer } from "./DocumentDetailDrawer";

const document: DocumentSummary = {
  document_id: "a".repeat(32),
  original_filename: "sample.pdf",
  stored_filename: `${"a".repeat(32)}_sample.pdf`,
  sha256: "c".repeat(64),
  imported_at: "2026-12-01T00:00:00+00:00",
  status: "completed",
  page_count: 2,
  chunk_count: 3,
  settings: { chunk_size: 500, overlap: 80 },
};

const chunks: ChunkListResponse = {
  document_id: "a".repeat(32),
  items: [
    {
      chunk_id: `${"a".repeat(32)}:p1:c1`,
      document_id: "a".repeat(32),
      document_filename: "sample.pdf",
      page_number: 1,
      chunk_index: 1,
      char_count: 20,
      text: "操作系统是管理资源的系统软件。",
    },
  ],
  total: 1,
  offset: 0,
  limit: 20,
};

function renderDrawer() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      <DocumentDetailDrawer
        document={document}
        open
        onOpenChange={() => {}}
      />
    </QueryClientProvider>,
  );
}

describe("DocumentDetailDrawer", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn().mockImplementation((url: string) => {
      // 按 URL 分流：详情接口返回文档元数据，分块接口返回分块数据。
      const payload = String(url).includes("/chunks") ? chunks : document;

      return Promise.resolve(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("抽屉打开时渲染元数据与分块内容（DialogPortal 上下文正常）", async () => {
    renderDrawer();

    // 元数据区
    expect(await screen.findByText("sample.pdf")).toBeInTheDocument();
    expect(await screen.findByText("文本块（共 1 个）")).toBeInTheDocument();

    // 分块内容（含页码定位）
    expect(
      await screen.findByText("操作系统是管理资源的系统软件。"),
    ).toBeInTheDocument();
    expect(screen.getByText("第 1 页")).toBeInTheDocument();
  });
});
