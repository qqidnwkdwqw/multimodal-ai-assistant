
# 混合检索模块：结合 BGE 语义检索与 BM25 关键词检索，使用 RRF 融合排名

import json
from pathlib import Path
from typing import Any

from src.config import DEFAULT_CONFIG
from src.retrieval.embedding import DEVICE, load_embedding_model
from src.retrieval.similarity import search_chunks as dense_search_chunks
from src.retrieval.bm25 import (
    build_bm25_index,
    search_chunks as bm25_search_chunks
)


# RRF 默认参数：统一从 config 模块读取
DEFAULT_RRF_K = DEFAULT_CONFIG.retrieval.rrf_k

# 每个检索器参与融合的候选数量
DEFAULT_CANDIDATE_K = DEFAULT_CONFIG.retrieval.candidate_k


def validate_corpus_compatibility(
    embedded_result: dict[str, Any],
    bm25_index: dict[str, Any]
) -> None:
    """检查 BGE 和 BM25 是否使用相同的文本块。

    参数：
        embedded_result：包含文本和向量的 BGE 数据。
        bm25_index：已经构建好的 BM25 索引。

    返回：
        无返回值，数据不一致时抛出异常。
    """

    # 检查输入类型
    if not isinstance(embedded_result, dict):
        raise ValueError("BGE 数据格式不正确。")

    if not isinstance(bm25_index, dict):
        raise ValueError("BM25 索引格式不正确。")

    # 获取两个检索器使用的文本块
    dense_chunks = embedded_result.get("chunks")
    sparse_chunks = bm25_index.get("chunks")

    if not isinstance(dense_chunks, list) or not dense_chunks:
        raise ValueError("BGE 数据缺少有效文本块。")

    if not isinstance(sparse_chunks, list) or not sparse_chunks:
        raise ValueError("BM25 索引缺少有效文本块。")

    # 将文本块转换为以 chunk_id 为键的字典
    def build_chunk_map(chunks, source_name):
        """建立文本块 ID 映射，并检查重复和无效数据。"""

        chunk_map = {}

        for chunk in chunks:

            # 每个文本块都应为字典
            if not isinstance(chunk, dict):
                raise ValueError(f"{source_name} 文本块格式不正确。")

            chunk_id = chunk.get("chunk_id")
            text = chunk.get("text")

            # 检查文本块 ID
            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError(f"{source_name} 存在无效文本块 ID。")

            # 不允许重复 ID
            if chunk_id in chunk_map:
                raise ValueError(
                    f"{source_name} 存在重复文本块：{chunk_id}"
                )

            # 检查正文
            if not isinstance(text, str):
                raise ValueError(
                    f"{source_name} 文本块正文无效：{chunk_id}"
                )

            chunk_map[chunk_id] = text

        return chunk_map

    # 分别建立文本块映射
    dense_map = build_chunk_map(dense_chunks, "BGE")
    sparse_map = build_chunk_map(sparse_chunks, "BM25")

    # 文本块 ID 集合必须一致
    if dense_map.keys() != sparse_map.keys():
        raise ValueError(
            "BGE 和 BM25 的文本块 ID 不一致，不能进行公平融合。"
        )

    # 相同 ID 对应的文本内容也必须一致
    for chunk_id in dense_map:

        if dense_map[chunk_id] != sparse_map[chunk_id]:
            raise ValueError(
                f"两个检索器的文本内容不一致：{chunk_id}"
            )


def reciprocal_rank_fusion(
    dense_results: list[dict[str, Any]],
    bm25_results: list[dict[str, Any]],
    top_k: int = DEFAULT_CONFIG.retrieval.top_k,
    rrf_k: int = DEFAULT_RRF_K
) -> list[dict[str, Any]]:
    """根据两组检索结果的排名计算 RRF 融合分数。

    参数：
        dense_results：BGE 检索结果，按相似度降序排列。
        bm25_results：BM25 检索结果，按 BM25 分数降序排列。
        top_k：最终返回的文本块数量。
        rrf_k：RRF 平滑参数。

    返回：
        按 RRF 分数降序排列的融合结果。
    """

    # 检查两个排名参数
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("top_k 必须是正整数。")

    if isinstance(rrf_k, bool) or not isinstance(rrf_k, int) or rrf_k <= 0:
        raise ValueError("rrf_k 必须是正整数。")

    # 检查检索结果类型
    if not isinstance(dense_results, list):
        raise ValueError("BGE 检索结果必须是列表。")

    if not isinstance(bm25_results, list):
        raise ValueError("BM25 检索结果必须是列表。")

    # 使用 chunk_id 合并两个检索器的结果
    fused_results = {}

    # 分别处理 BGE 和 BM25 排名
    for source, results in (
        ("dense", dense_results),
        ("bm25", bm25_results)
    ):

        # 通过列表位置确定排名，从 1 开始
        for rank, result in enumerate(results, start=1):

            if not isinstance(result, dict):
                raise ValueError("检索结果格式不正确。")

            chunk_id = result.get("chunk_id")

            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError("检索结果缺少有效 chunk_id。")

            # 第一次遇到文本块时，初始化融合记录
            if chunk_id not in fused_results:

                fused_results[chunk_id] = {
                    "chunk_id": chunk_id,
                    "document_id": result.get("document_id"),
                    "document_filename": result.get("document_filename"),
                    "page_number": result.get("page_number"),
                    "text": result.get("text"),
                    "rrf_score": 0.0,
                    "dense_rank": None,
                    "bm25_rank": None,
                    "dense_similarity": None,
                    "bm25_score": None
                }

            item = fused_results[chunk_id]

            # 避免同一检索器重复返回相同文本块
            rank_key = f"{source}_rank"

            if item[rank_key] is not None:
                raise ValueError(
                    f"{source} 检索结果存在重复 ID：{chunk_id}"
                )

            # 两个检索器之间只需共享 chunk_id
            # 优先保留已有来源信息，缺失时补齐
            for field in (
                "document_id",
                "document_filename",
                "page_number",
                "text"
            ):
                incoming_value = result.get(field)

                # 同一 chunk_id 不允许对应不同来源或不同正文。
                if (
                    item[field] is not None
                    and incoming_value is not None
                    and item[field] != incoming_value
                ):
                    raise ValueError(
                        f"两个检索器的来源信息不一致：{chunk_id}，字段：{field}"
                    )

                if item[field] is None:
                    item[field] = incoming_value

            # 保存当前文本块在该检索器中的排名
            item[rank_key] = rank

            # RRF：排名越靠前，贡献越大
            item["rrf_score"] += 1.0 / (rrf_k + rank)

            # 保留原始分数，方便后续分析
            if source == "dense":
                item["dense_similarity"] = result.get("similarity")
            else:
                item["bm25_score"] = result.get("bm25_score")

    # 将字典转换为列表
    ranked_results = list(fused_results.values())

    # 按 RRF 分数降序排列
    # 分数相同时，优先保留 BGE 中排名较高的结果
    ranked_results.sort(
        key=lambda item: (
            -item["rrf_score"],
            item["dense_rank"] if item["dense_rank"] is not None else float("inf"),
            item["bm25_rank"] if item["bm25_rank"] is not None else float("inf")
        )
    )

    final_results = []

    # 返回前 top_k 个融合结果
    for rank, item in enumerate(ranked_results[:top_k], start=1):

        final_results.append({
            "rank": rank,
            **item,
            "score": item["rrf_score"],
            "retrieval_method": "hybrid_rrf"
        })

    return final_results


def search_chunks(
    query: str,
    embedded_result: dict[str, Any],
    bm25_index: dict[str, Any],
    model: Any,
    top_k: int = DEFAULT_CONFIG.retrieval.top_k,
    candidate_k: int = DEFAULT_CANDIDATE_K,
    rrf_k: int = DEFAULT_RRF_K
) -> list[dict[str, Any]]:
    """执行 BGE 和 BM25 检索，并融合结果。

    参数：
        query：用户输入的问题。
        embedded_result：BGE 向量化后的文本块数据。
        bm25_index：已构建的 BM25 索引。
        model：已加载的 Embedding 模型。
        top_k：最终返回的结果数量。
        candidate_k：每种检索器参与融合的候选数量。
        rrf_k：RRF 平滑参数。

    返回：
        经过 RRF 融合的 Top-K 检索结果。
    """

    # 检查查询内容
    if not isinstance(query, str) or not query.strip():
        raise ValueError("查询内容不能为空。")

    # 检查结果数量
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("top_k 必须是正整数。")

    # 候选数量必须覆盖最终需要的结果数量
    if (
        isinstance(candidate_k, bool)
        or not isinstance(candidate_k, int)
        or candidate_k < top_k
    ):
        raise ValueError("candidate_k 必须是不小于 top_k 的整数。")

    # 检查两个检索器是否使用相同语料
    validate_corpus_compatibility(
        embedded_result,
        bm25_index
    )

    # BGE：根据向量相似度检索候选文本块
    dense_results = dense_search_chunks(
        query=query,
        embedded_result=embedded_result,
        model=model,
        top_k=candidate_k
    )

    # BM25：根据词语匹配情况检索候选文本块
    bm25_results = bm25_search_chunks(
        query=query,
        bm25_index=bm25_index,
        top_k=candidate_k
    )

    # 融合两种检索结果的排名
    return reciprocal_rank_fusion(
        dense_results=dense_results,
        bm25_results=bm25_results,
        top_k=top_k,
        rrf_k=rrf_k
    )


def main() -> None:
    """读取数据、构建 BM25 索引并执行混合检索。"""

    # 提供默认数据路径
    default_chunks_path = Path(
        "data/processed/operating_systems_sample_chunks.json"
    )

    default_embeddings_path = Path(
        "data/processed/operating_systems_sample_chunks_embeddings.json"
    )

    # 允许输入其他文件路径，直接回车使用默认文件
    raw_chunks_path = input(
        f"文本分块 JSON 路径（默认 {default_chunks_path}）："
    ).strip().strip('"')

    raw_embeddings_path = input(
        f"Embedding JSON 路径（默认 {default_embeddings_path}）："
    ).strip().strip('"')

    chunks_path = Path(
        raw_chunks_path or default_chunks_path
    ).expanduser()

    embeddings_path = Path(
        raw_embeddings_path or default_embeddings_path
    ).expanduser()

    # 先接收查询，避免输入无效时仍加载模型
    query = input("请输入检索问题：").strip()
    raw_top_k = input("返回结果数量（默认 5）：").strip()

    try:
        top_k = (
            int(raw_top_k)
            if raw_top_k
            else DEFAULT_CONFIG.retrieval.top_k
        )

        if top_k <= 0:
            raise ValueError("Top-K 必须大于 0。")

        if not query:
            raise ValueError("检索问题不能为空。")

        # 读取两份 JSON 数据
        chunk_result = json.loads(
            chunks_path.read_text(encoding="utf-8")
        )

        embedded_result = json.loads(
            embeddings_path.read_text(encoding="utf-8")
        )

        # 构建 BM25 索引
        bm25_index = build_bm25_index(chunk_result)

        # 加载模型前先检查两份文本块是否一致
        validate_corpus_compatibility(
            embedded_result,
            bm25_index
        )

        # 获取生成文档向量时使用的模型名称
        model_name = embedded_result["embedding_info"]["model_name"]

        # 查询与文档必须使用同一个 BGE 模型
        model = load_embedding_model(
            model_name=model_name,
            device=DEVICE
        )

        # 执行混合检索
        results = search_chunks(
            query=query,
            embedded_result=embedded_result,
            bm25_index=bm25_index,
            model=model,
            top_k=top_k,
            candidate_k=max(DEFAULT_CANDIDATE_K, top_k)
        )

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        json.JSONDecodeError
    ) as error:
        print(f"混合检索失败：{error}")
        return

    if not results:
        print("没有找到检索结果。")
        return

    # 展示融合结果及两个检索器的原始排名
    print("\n========== BGE + BM25 混合检索结果 ==========")

    for result in results:

        print(f"\n融合排名：{result['rank']}")
        print(f"RRF 分数：{result['rrf_score']:.6f}")
        print(f"文本块编号：{result['chunk_id']}")
        print(f"BGE 排名：{result['dense_rank']}")
        print(f"BM25 排名：{result['bm25_rank']}")
        print(f"BGE 相似度：{result['dense_similarity']}")
        print(f"BM25 分数：{result['bm25_score']}")
        print(f"来源文档：{result['document_filename']}")
        print(f"页码：第 {result['page_number']} 页")
        print(f"正文：{result['text']}")


if __name__ == "__main__":
    main()
