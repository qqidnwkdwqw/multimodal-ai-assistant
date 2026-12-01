---
type: directory
node_id: dir__src
source_path: src
graph_level: 1
tags:
  - directory
  - source
  - project-map
  - graph-level-1
---
# src

## 目录职责

项目主要源代码目录，包含五个核心子包（document_parser、document_store、pipelines、retrieval、rag）、统一配置模块 config.py 与 Web API 适配层（web_api，W1～W8 新增）。

## 上级目录

- [[00_项目总览]]

## 重要子目录

- [[10_目录节点/dir__src__document_parser]]
- [[10_目录节点/dir__src__document_store]]
- [[10_目录节点/dir__src__pipelines]]
- [[10_目录节点/dir__src__retrieval]]
- [[10_目录节点/dir__src__rag]]
- [[10_目录节点/dir__src__web_api]]

## 说明

`src` 是项目主干代码入口，现已通过 `pyproject.toml` 安装为常规包（`src/__init__.py`）。`config.py` 集中管理默认配置；`document_parser` 把 PDF 转换为可检索文本块；`document_store` 负责文件存储与 SQLite 登记；`pipelines` 编排单文档与批量导入；`retrieval` 负责检索、多文档检索和评估；`rag` 负责基于检索证据生成回答与质量评估；`web_api` 是 FastAPI 适配层（REST + SSE + 线程池任务 + SQLite 观测），把上述能力以 API 形式对外提供，AI 核心不反向依赖 Web。
