
# 测试语义检索功能，检查查询编码、余弦相似度和结果排序。

from typing import cast

import numpy as np
import pytest
from sentence_transformers import SentenceTransformer

from src.retrieval.similarity import (
    QUERY_INSTRUCTION,
    encode_query,
    cosine_similarity,
    search_chunks,
)


# 创建模拟模型，避免测试时重复加载真正的 Embedding 模型
class FakeEmbeddingModel:

    def __init__(
        self,
        vector: list[float],  # 预先指定的查询向量，用于控制测试结果
    ):
        self.vector = vector
        self.received_texts = []

    # 模拟 SentenceTransformer 的 encode 方法
    def encode(
        self,
        texts: list[str],  # 接收到的待编码文本
        **kwargs,  # 接收其他编码参数，模拟真实模型接口
    ) -> np.ndarray:

        self.received_texts = texts

        # 返回测试中预先指定的向量
        return np.array(
            [self.vector],
            dtype=np.float32,
        )


def create_fake_model(vector: list[float]) -> SentenceTransformer:
    """创建模拟模型，并通过 cast 处理静态类型检查。"""
    return cast(SentenceTransformer, FakeEmbeddingModel(vector))


# 测试用户问题是否添加了正确的 BGE 查询指令
def test_encode_query_adds_instruction():

    model = create_fake_model([0.6, 0.8])

    encode_query(
        query="SVM 是什么？",
        model=model,
    )

    # 检查实际发送给模型的文本是否包含查询指令
    assert model.received_texts == [
        QUERY_INSTRUCTION + "SVM 是什么？"
    ]


# 测试空问题是否会被拒绝
def test_encode_query_rejects_empty_query():

    model = create_fake_model([0.6, 0.8])

    with pytest.raises(ValueError):
        encode_query(
            query="   ",
            model=model,
        )


# 测试余弦相似度的计算结果
def test_cosine_similarity():

    # 设置一个查询向量和三个文档向量
    query_vector = np.array(
        [1.0, 0.0],
        dtype=np.float32,
    )

    document_vectors = np.array([
        [1.0, 0.0],    # 与查询方向相同
        [0.0, 1.0],    # 与查询方向垂直
        [-1.0, 0.0],   # 与查询方向相反
    ], dtype=np.float32)

    scores = cosine_similarity(
        query_vector=query_vector,
        document_vectors=document_vectors,
    )

    # 同方向为 1，垂直为 0，反方向为 -1
    assert np.allclose(scores, [1.0, 0.0, -1.0])


# 测试查询向量与文档向量维度不一致时是否报错
def test_cosine_similarity_rejects_dimension_mismatch():

    query_vector = np.array([1.0, 0.0])

    document_vectors = np.array([
        [1.0, 0.0, 0.0]
    ])

    with pytest.raises(ValueError):
        cosine_similarity(
            query_vector,
            document_vectors,
        )


# 测试零向量不会造成除零错误
def test_cosine_similarity_handles_zero_vectors():

    query_vector = np.array([1.0, 0.0])

    document_vectors = np.array([
        [0.0, 0.0],
        [1.0, 0.0],
    ])

    scores = cosine_similarity(
        query_vector,
        document_vectors,
    )

    assert np.allclose(scores, [0.0, 1.0])


# 测试检索结果是否按相似度从高到低排列
def test_search_chunks_returns_top_results():

    # 模拟模型返回的查询向量
    model = create_fake_model([1.0, 0.0])

    # 构造三个文本块及其对应的向量
    embedded_result = {
        "chunks": [
            {
                "chunk_id": "test:p1:c1",
                "document_filename": "test.pdf",
                "page_number": 1,
                "text": "内容 A",
                "embedding": [0.0, 1.0],
            },
            {
                "chunk_id": "test:p1:c2",
                "document_filename": "test.pdf",
                "page_number": 1,
                "text": "内容 B",
                "embedding": [1.0, 0.0],
            },
            {
                "chunk_id": "test:p2:c1",
                "document_filename": "test.pdf",
                "page_number": 2,
                "text": "内容 C",
                "embedding": [-1.0, 0.0],
            },
        ]
    }

    results = search_chunks(
        query="测试问题",
        embedded_result=embedded_result,
        model=model,
        top_k=2,
    )

    # 内容 B 最相关，内容 A 次之
    assert [item["chunk_id"] for item in results] == [
        "test:p1:c2",
        "test:p1:c1",
    ]

    assert results[0]["similarity"] == pytest.approx(1.0)
    assert results[1]["similarity"] == pytest.approx(0.0)

    # 检查检索结果是否保留原始页码
    assert results[0]["page_number"] == 1

    # 检查排序编号是否从 1 开始
    assert [item["rank"] for item in results] == [1, 2]


# 测试 top_k 超过文本块数量时是否正常返回
def test_search_chunks_top_k_exceeds_chunk_count():

    model = create_fake_model([1.0, 0.0])

    embedded_result = {
        "chunks": [
            {
                "chunk_id": "test:p1:c1",
                "page_number": 1,
                "text": "内容 A",
                "embedding": [1.0, 0.0],
            }
        ]
    }

    results = search_chunks(
        query="测试问题",
        embedded_result=embedded_result,
        model=model,
        top_k=5,
    )

    assert len(results) == 1


# 测试没有可检索文本块时是否正确报错
def test_search_chunks_rejects_empty_chunks():

    model = create_fake_model([1.0, 0.0])

    with pytest.raises(ValueError):
        search_chunks(
            query="测试问题",
            embedded_result={"chunks": []},
            model=model,
        )


# 测试无效的 top_k 参数是否被拒绝
@pytest.mark.parametrize(
    "top_k",       # 需要测试的结果数量
    [0, -1, 1.5],  # 包含零、负数和非整数
)
def test_search_chunks_rejects_invalid_top_k(top_k):

    model = create_fake_model([1.0, 0.0])

    embedded_result = {
        "chunks": [
            {
                "chunk_id": "test:p1:c1",
                "page_number": 1,
                "text": "内容 A",
                "embedding": [1.0, 0.0],
            }
        ]
    }

    with pytest.raises(ValueError):
        search_chunks(
            query="测试问题",
            embedded_result=embedded_result,
            model=model,
            top_k=top_k,
        )
