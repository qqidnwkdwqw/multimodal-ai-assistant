---
type: file
node_id: file__src__retrieval__embedding
source_path: src/retrieval/embedding.py
graph_level: 3
tags:
  - file
  - retrieval
  - project-map
  - graph-level-3
---
# embedding.py

## 文件路径

`src/retrieval/embedding.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

加载 BGE Embedding 模型，对文本块进行批量向量化，并把向量写回文本块数据结构。

## 函数/方法清单

### `load_embedding_model(model_name=MODEL_NAME, device=DEVICE)`

- **作用**：加载 SentenceTransformer Embedding 模型；指定 cuda 但环境不可用时提前报错。
- **参数**：
  - `model_name`（str）：模型名称，默认 `BAAI/bge-small-zh-v1.5`。
  - `device`（str）：运行设备，默认 `cpu`。
- **返回**：SentenceTransformer 模型对象。

### `encode_texts(texts, model, batch_size=8)`

- **作用**：批量生成文本向量（归一化、float32）；空列表时按模型维度返回空数组。
- **参数**：
  - `texts`（list[str]）：待向量化文本列表。
  - `model`（SentenceTransformer）：已加载模型。
  - `batch_size`（int）：批处理大小，默认 8。
- **返回**：np.ndarray，二维数组，每行一个文本向量。

### `embed_chunks(chunk_result, model, model_name=MODEL_NAME, batch_size=8)`

- **作用**：对分块结果的每个文本块生成向量，并把 `embedding` 字段写回每个块。
- **参数**：
  - `chunk_result`（dict）：分块模块输出（document、chunks、chunk_settings）。
  - `model`（SentenceTransformer）：已加载模型。
  - `model_name`（str）：记录进 embedding_info 的模型名。
  - `batch_size`（int）：批处理大小。
- **返回**：dict，含 document、chunk_settings、embedding_info（model_name、device、batch_size、normalize_embeddings、embedding_dimension）、chunk_count、chunks（每块多一个 embedding 字段）。

### `main()`

- **作用**：交互式入口——读取分块 JSON，加载模型，向量化并保存 `<原名>_embeddings.json`。

## 模块常量

- `MODEL_NAME` / `DEVICE` / `BATCH_SIZE`：取自统一配置 `DEFAULT_CONFIG.embedding`（"BAAI/bge-small-zh-v1.5" / "cpu" / 8）；`normalize_embeddings` 同样来自统一配置（当前为 True）。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]（默认值）、sentence-transformers、torch、numpy。
- 被 `similarity.py`、`hybrid.py`、`run_evaluation.py`、`compare_retrieval.py`、`document_ingestion.py`、`batch_ingestion.py`、`document_manager.py`、两个实验入口 import（主要用 `load_embedding_model` 和常量）。
