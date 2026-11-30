
# 先将得到问题的embedding向量，再与各个文档块向量计算与余弦相似度，并选择相似度最高的top_k个文本块

import json
from pathlib import Path
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer

from src.config import DEFAULT_CONFIG
from src.retrieval.embedding import DEVICE, load_embedding_model


# BGE 模型针对短文本查询推荐使用的指令。这句指令就像是一个“开关”，激活了模型内部专门处理 Query 的神经元
QUERY_INSTRUCTION = DEFAULT_CONFIG.retrieval.query_instruction


# 将用户输入的问题转换为 Embedding 向量
def encode_query(
    query: str,                         # 用户输入的问题或检索关键词
    model: SentenceTransformer,          # 已经加载好的 Embedding 模型
) -> np.ndarray:

    # 检查用户输入，避免空字符串参与向量化
    if not isinstance(query, str) or not query.strip():
        raise ValueError("查询内容不能为空。")

    query = query.strip()

    # BGE 对短查询和长文档有不同的输入方式
    # 文档正文直接编码，用户问题则在前面添加检索指令
    instructed_query = QUERY_INSTRUCTION + query

    # 将问题转换为归一化向量
    query_embedding = model.encode(
        [instructed_query],
        convert_to_numpy=True,
        normalize_embeddings=(
            DEFAULT_CONFIG.embedding.normalize_embeddings
        ),
        show_progress_bar=False,
    )

    # 转换为 NumPy 数组，方便后续进行数学运算
    query_embedding = np.asarray(
        query_embedding,
        dtype=np.float32,
    )

    # 数组维度必须是2，否则后面计算格式对不上。当前只输入了一个问题，因此应该只返回一个向量
    if query_embedding.ndim != 2 or query_embedding.shape[0] != 1:
        raise ValueError("模型返回的查询向量格式不正确。")

    # 返回的是一维向量
    return query_embedding[0]


# 计算一个查询向量与多个文档向量之间的余弦相似度
def cosine_similarity(
    query_vector: np.ndarray,            # 用户问题对应的一维向量
    document_vectors: np.ndarray,        # 所有文本块组成的二维向量矩阵
) -> np.ndarray:

    # 统一转换为 float32，保证后续计算的数据类型一致
    query_vector = np.asarray(query_vector, dtype=np.float32)
    document_vectors = np.asarray(
        document_vectors,
        dtype=np.float32,
    )

    # 检查输入向量的维度
    if query_vector.ndim != 1:
        raise ValueError("查询向量必须是一维数组。")

    if document_vectors.ndim != 2:
        raise ValueError("文档向量必须是二维数组。")

    if document_vectors.shape[0] == 0:
        return np.empty(0, dtype=np.float32)

    # 两组向量必须具有相同的维度，才能进行比较
    if query_vector.shape[0] != document_vectors.shape[1]:
        raise ValueError("查询向量和文档向量的维度不一致。")

    # 检查数据中是否存在 NaN 或无穷大，防止产生无效分数
    if not np.isfinite(query_vector).all():
        raise ValueError("查询向量中包含无效数值。")

    if not np.isfinite(document_vectors).all():
        raise ValueError("文档向量中包含无效数值。")

    # 计算查询向量的模长
    query_norm = np.linalg.norm(query_vector)
    # 计算文档向量每一行的模长
    document_norms = np.linalg.norm(
        document_vectors,
        axis=1,
    )

    # 余弦相似度的分母是两个向量长度的乘积
    denominators = query_norm * document_norms

    # 初始化相似度数组，避免零向量导致除零错误
    scores = np.zeros(
        len(document_vectors),
        dtype=np.float32,
    )

    # 计算余弦值：计算向量点积，并除以两个向量长度的乘积
    # 对归一化向量来说，这一步等价于直接计算点积（模长均为1），但这里还是要考虑没有归一化的情况
    np.divide(
        document_vectors @ query_vector,  # 分子，矩阵乘法
        denominators,  # 分母
        out=scores,
        where=denominators > 0,   # 做除法的条件
    )

    # 返回问题向量和各个文档块向量的余弦相似度，限制浮点计算产生的微小越界，使结果保持在 [-1, 1]
    return np.clip(scores, -1.0, 1.0)


# 根据用户问题，从文档文本块中检索最相关的内容
def search_chunks(
    query: str,                         # 用户输入的检索问题
    embedded_result: dict[str, Any],    # 已经完成向量化的完整文档数据
    model: SentenceTransformer,         # 与文档向量使用相同的 Embedding 模型
    top_k: int = DEFAULT_CONFIG.retrieval.top_k,
) -> list[dict[str, Any]]:

    # 检查需要返回的结果数量
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k <= 0:
        raise ValueError("top_k 必须是大于 0 的整数。")

    # 获取向量化文件中的文本块列表
    chunks = embedded_result.get("chunks")

    if not isinstance(chunks, list) or not chunks:
        raise ValueError("没有可供检索  的文本块。")

    # 提取所有文本块的 Embedding 向量
    vectors = []

    for index, chunk in enumerate(chunks):

        if not isinstance(chunk, dict):
            raise ValueError(f"第 {index + 1} 个文本块的数据格式不正确。")

        embedding = chunk.get("embedding")

        if not isinstance(embedding, list):
            raise ValueError(f"第 {index + 1} 个文本块缺少有效向量。")

        vectors.append(embedding)

    # 将列表转换为二维数组，每一行代表一个文本块的向量
    try:
        document_vectors = np.asarray(
            vectors,
            dtype=np.float32,
        )
    except (TypeError, ValueError) as error:
        raise ValueError("文档向量数据格式不正确。") from error

    if document_vectors.ndim != 2:
        raise ValueError("文档向量必须构成二维矩阵。")

    if document_vectors.shape[0] != len(chunks):
        raise ValueError("文本块数量和向量数量不一致。")

    # 将用户问题转换为向量
    query_vector = encode_query(
        query=query,
        model=model,
    )

    # 计算问题与所有文本块之间的余弦相似度
    scores = cosine_similarity(
        query_vector=query_vector,
        document_vectors=document_vectors,
    )

    # 按照相似度从高到低排列索引
    # stable 表示分数相同时尽量保持原来的顺序
    # argsort返回的是索引
    sorted_indices = np.argsort(
        -scores,  # 按score降序
        kind="stable",  # 保证排序是稳定的
    )

    # 取出前 top_k 个索引，如果文本块不足 top_k 就全部返回
    top_indices = sorted_indices[:top_k]

    results = []

    # 根据排序后的索引获取对应文本，保留原始来源信息
    for rank, index in enumerate(top_indices, start=1):

        chunk = chunks[int(index)]

        results.append({
            "rank": rank,
            "chunk_id": chunk.get("chunk_id"),
            "document_id": chunk.get("document_id"),
            "document_filename": chunk.get("document_filename"),
            "page_number": chunk.get("page_number"),
            "text": chunk.get("text"),
            "similarity": float(scores[index]),
        })

    return results


# 程序入口：读取向量文件、接收问题并展示检索结果
def main() -> None:

    # 输入之前生成的 Embedding JSON 文件路径
    raw_path = input("请输入 Embedding JSON 文件路径：").strip().strip('"')
    input_path = Path(raw_path).expanduser().resolve()

    # 检查输入文件是否存在，以及扩展名是否正确
    if not input_path.is_file():
        print(f"文件不存在：{input_path}")
        return

    if input_path.suffix.lower() != ".json":
        print("输入文件必须是 JSON 文件。")
        return

    # 读取已经保存的文本块和对应向量
    try:
        embedded_result = json.loads(
            input_path.read_text(encoding="utf-8")
        )

        if not isinstance(embedded_result, dict):
            raise ValueError("JSON 顶层数据必须是字典。")

        # 获取生成文档向量时使用的模型信息
        embedding_info = embedded_result.get("embedding_info")

        if not isinstance(embedding_info, dict):
            raise ValueError("缺少 Embedding 模型信息。")

        model_name = embedding_info.get("model_name")

        if not isinstance(model_name, str) or not model_name:
            raise ValueError("向量文件中的模型名称无效。")

    except (json.JSONDecodeError, ValueError, OSError) as error:
        print(f"读取文件失败：{error}")
        return

    # 使用与生成文档向量相同的模型，当前设备使用 CPU
    try:
        model = load_embedding_model(
            model_name=model_name,
            device=DEVICE,
        )
    except (ValueError, RuntimeError, OSError) as error:
        print(f"模型加载失败：{error}")
        return

    # 接收用户的问题以及希望返回的结果数量
    query = input("请输入你的问题：").strip()
    raw_top_k = input("返回前几个结果（默认 5）：").strip()

    try:
        # 用户没有输入数量时，使用统一配置的默认结果数量
        top_k = (
            int(raw_top_k)
            if raw_top_k
            else DEFAULT_CONFIG.retrieval.top_k
        )

        # 执行语义检索
        results = search_chunks(
            query=query,
            embedded_result=embedded_result,
            model=model,
            top_k=top_k,
        )

    except (ValueError, TypeError) as error:
        print(f"检索失败：{error}")
        return

    # 逐条显示检索结果及其来源信息
    print("\n检索结果：")

    for result in results:
        print(f"\n排名：{result['rank']}")
        print(f"相似度：{result['similarity']:.4f}")
        print(f"来源文档：{result['document_filename']}")
        print(f"页码：第 {result['page_number']} 页")
        print(f"文本块编号：{result['chunk_id']}")
        print(f"正文：{result['text']}")


if __name__ == "__main__":
    main()
