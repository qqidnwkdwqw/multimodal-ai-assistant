import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { MarkdownView } from "./MarkdownView";

describe("MarkdownView", () => {
  it("渲染普通文本", () => {
    render(<MarkdownView content="操作系统是管理资源的系统软件。" />);

    expect(
      screen.getByText("操作系统是管理资源的系统软件。"),
    ).toBeInTheDocument();
  });

  it("把 [E1] 引用渲染为可点击标记", () => {
    const onCitationClick = vi.fn();

    render(
      <MarkdownView
        content="操作系统是系统软件 [E1]，负责管理资源 [E2]。"
        onCitationClick={onCitationClick}
      />,
    );

    fireEvent.click(screen.getByText("[E1]"));
    fireEvent.click(screen.getByText("[E2]"));

    expect(onCitationClick).toHaveBeenNthCalledWith(1, "E1");
    expect(onCitationClick).toHaveBeenNthCalledWith(2, "E2");
  });

  it("多行回答保留换行", () => {
    render(
      <MarkdownView content={"第一行\n第二行 [E3]"} onCitationClick={vi.fn()} />,
    );

    expect(screen.getByText("[E3]")).toBeInTheDocument();
  });
});
