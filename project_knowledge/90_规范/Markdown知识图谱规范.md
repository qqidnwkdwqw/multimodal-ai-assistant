---
type: standard
node_id: standard__markdown_graph
source_path: project_knowledge/90_规范/Markdown知识图谱规范.md
graph_level: 3
tags:
  - standard
  - obsidian
  - project-map
  - graph-level-3
---
# Markdown知识图谱规范

## 节点范围

本次知识图谱只记录项目主干结构：核心目录、核心 Python 文件、主要实验脚本和代表性测试文件。

## 命名规则

- 目录节点使用 `dir__` 前缀。
- 文件节点使用 `file__` 前缀。
- 路径分隔符使用双下划线转换。
- 所有节点使用真实相对路径作为 `source_path`。

## 链接规则

- 主要采用目录层级链接：项目总览到主要目录，目录到子目录，目录到核心文件。
- 使用 Obsidian 内部链接格式，链接目标必须是实际生成的笔记。
- 不为了增加连接数量而添加未经确认的关系。

## 内容规则

- 每篇笔记只保留一个一级标题。
- YAML 属性仅保留 `type`、`node_id`、`source_path`、`graph_level`、`tags`；其中 `graph_level` 是正式属性（取值 0～3：0 总览/主干、1 根目录一级目录、2 二级目录与代表性测试、3 核心源码文件），`tags` 必须包含 `project-map` 和与 graph_level 一致的 `graph-level-N` 标签。
- 使用中文说明，代码文件名、目录名和技术名称保留英文。
- 不复制源代码，不展开大型数据文件和自动生成文件。

## 文件节点补充规则

- 每个模块文件节点（`src/`、`experiments/` 下的核心文件）在"主要用途"之后增加"函数/方法清单"章节。
- 每个函数/方法写明：作用、参数（名称、类型、含义、默认值）、返回结构、抛出的异常（如有）。
- 类文件（如 retriever.py、llm_client.py、rag_pipeline.py）以"类与方法清单"组织，先写类再列方法。
- 私有函数（`_` 开头）也需要列出，但标注"私有"。
- 每个文件节点最后补充"依赖与调用"章节，说明该模块依赖哪些其他节点、被哪些模块调用。
- 目录节点的"核心文件"链接必须与实际存在的文件节点一一对应。
