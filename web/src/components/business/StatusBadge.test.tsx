import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusBadge, taskTypeLabel } from "./StatusBadge";

describe("StatusBadge", () => {
  it("映射已知状态为中文标签", () => {
    const { rerender } = render(<StatusBadge status="completed" />);
    expect(screen.getByText("已完成")).toBeInTheDocument();

    rerender(<StatusBadge status="running" />);
    expect(screen.getByText("运行中")).toBeInTheDocument();

    rerender(<StatusBadge status="failed" />);
    expect(screen.getByText("失败")).toBeInTheDocument();
  });

  it("未知状态回退为原始值", () => {
    render(<StatusBadge status="future_status" />);
    expect(screen.getByText("future_status")).toBeInTheDocument();
  });
});

describe("taskTypeLabel", () => {
  it("映射已知任务类型", () => {
    expect(taskTypeLabel("rag_ask")).toBe("RAG 问答");
    expect(taskTypeLabel("document_import")).toBe("文档导入");
  });

  it("未知任务类型回退为原始值", () => {
    expect(taskTypeLabel("cv_inference")).toBe("cv_inference");
  });
});
