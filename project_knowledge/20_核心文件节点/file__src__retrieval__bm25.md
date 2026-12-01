---
type: file
node_id: file__src__retrieval__bm25
source_path: src/retrieval/bm25.py
graph_level: 3
tags:
  - file
  - retrieval
  - project-map
  - graph-level-3
---
# bm25.py

## 文件路径

`src/retrieval/bm25.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

使用 jieba 分词构建 BM25 索引，并执行关键词检索。

## 函数/方法清单

### `tokenize_text(text)`

- **作用**：使用 jieba 精确模式分词，过滤标点和空白，英文统一转小写。
- **参数**：
  - `text`（str）：待分词文本。
- **返回**：list[str]，过滤后的词语列表；空文本返回空列表。

### `build_bm25_index(chunk_result, k1=DEFAULT_K1, b=DEFAULT_B)`

- **作用**：基于文本块构建 BM25 索引——分词、统计词频（DF）、文档长度与平均长度、计算 IDF（非负平滑形式）。
- **参数**：
  - `chunk_result`（dict）：分块模块输出（需含 chunks 列表，每块有 chunk_id、text）。
  - `k1`（float）：词频饱和参数，默认 1.5（来自统一配置 bm25_k1）。
  - `b`（float）：文档长度归一化参数，默认 0.75（来自统一配置 bm25_b），范围 [0,1]。
- **返回**：dict 索引，含 chunks、tokenized_corpus、document_frequencies、idf、document_lengths、average_document_length、document_count、k1、b、tokenizer。
- **异常**：参数非法、chunk_id 重复、分词后无有效词语时抛 ValueError。

### `search_chunks(query, bm25_index, top_k=DEFAULT_CONFIG.retrieval.top_k)`

- **作用**：计算查询与各文本块的 BM25 分数，返回 Top-K 结果（分数降序，同分保持原顺序）。
- **参数**：
  - `query`（str）：检索问题。
  - `bm25_index`（dict）：`build_bm25_index()` 的索引。
  - `top_k`（int）：返回结果数量，默认 5（来自统一配置）。
- **返回**：list[dict]，每项含 rank、chunk_id、document_filename、page_number、text、score、bm25_score、retrieval_method（"bm25"）；查询词全部不在索引中时返回空列表。

### `main()`

- **作用**：交互式入口——读取分块 JSON，构建索引，输入问题执行检索并打印结果。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]（DEFAULT_K1/DEFAULT_B/top_k）、jieba。
- 被 [[20_核心文件节点/file__src__retrieval__retriever]]、[[20_核心文件节点/file__src__retrieval__hybrid]]、[[20_核心文件节点/file__src__retrieval__compare_retrieval]]、[[20_核心文件节点/file__src__retrieval__multi_document_retriever]] 调用。
