---
type: directory
node_id: dir__web
source_path: web
graph_level: 2
tags:
  - directory
  - web
  - frontend
  - project-map
  - graph-level-2
---
# web

## 目录职责

前端 React 项目（W1～W8 新增）：多模态 AI 助手平台界面。技术栈 React 19 + TypeScript + Vite + Tailwind CSS v4 + shadcn/ui（Radix）；服务端状态用 TanStack Query，纯 UI 状态用 Zustand；图表 Recharts、架构图 @xyflow/react。前端只通过 `/api/v1` REST 与 SSE 与后端交互，不直接操作 Python。

## 上级目录

- [[00_项目总览]]

## 目录结构

- `src/app/`：路由、应用外壳（侧边栏/顶栏）与 Command Palette
- `src/api/`：类型化 API 客户端与 fetch 版 SSE 客户端（支持 Authorization 请求头，令牌不进 URL）
- `src/hooks/useJobStream.ts`：任务 SSE 订阅（断线重连 + 历史补发）
- `src/components/ui/`：L1 基础 UI（shadcn 风格）
- `src/components/business/`：L2 通用业务组件（DataTable / JobTimeline / UploadDropzone / EvidenceCard / MarkdownView 等）
- `src/features/`：L3 功能模块（documents / chat / evaluations / observability / results / architecture）
- `src/pages/`：L4 页面（项目总览 / AI 工作台 / 运行观测 / 模块架构 / 系统设置）

## 运行方式

```bash
npm install
npm run dev        # 开发服务器 5173，/api 代理到 8000
npm run build      # 生产构建（tsc + vite build），产物由 FastAPI 静态托管
npm test           # Vitest 组件测试
```

## 关联模块

- [[10_目录节点/dir__src__web_api]]
