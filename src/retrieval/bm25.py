
# BM25 检索模块：完成中文分词、索引构建和关键词检索

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import jieba

from src.config import DEFAULT_CONFIG

# 只保留中文、英文、数字和下划线
TOKEN_PATTERN = re.compile(r"^[\u4e00-\u9fffA-Za-z0-9_]+$")

# BM25 默认参数：统一从 config 模块读取
DEFAULT_K1 = DEFAULT_CONFIG.retrieval.bm25_k1
DEFAULT_B = DEFAULT_CONFIG.retrieval.bm25_b


def tokenize_text(text: str) -> list[str]:
    """将文本分词，返回过滤后的词语列表。

    参数：
        text：需要分词的文本。

    返回：
        词语列表，英文统一转换为小写。
    """

    # 检查输入类型
    if not isinstance(text, str):
        raise ValueError("输入文本必须是字符串。")

    # 空文本无需分词
    if not text.strip():
        return []

    # 使用 jieba 精确模式分词
    raw_tokens = jieba.lcut(text, cut_all=False)

    # 过滤空白和标点
    tokens = [
        token.strip().casefold()
        for token in raw_tokens
        if TOKEN_PATTERN.fullmatch(token.strip())
    ]

    return tokens


def build_bm25_index(
    chunk_result: dict[str, Any],
    k1: float = DEFAULT_K1,
    b: float = DEFAULT_B
) -> dict[str, Any]:
    """根据文本块构建 BM25 检索索引。

    参数：
        chunk_result：分块模块输出的完整字典。
        k1：控制词频增长的饱和程度。
        b：控制文档长度归一化程度。

    返回：
        包含词语、文档长度、IDF 和原始文本块的索引字典。
    """

    # k1 必须为正数
    if (
        isinstance(k1, bool)
        or not isinstance(k1, (int, float))
        or not math.isfinite(k1)
        or k1 <= 0
    ):
        raise ValueError("k1 必须是大于 0 的有限数值。")

    # b 控制长度归一化，范围为 [0, 1]
    if (
        isinstance(b, bool)
        or not isinstance(b, (int, float))
        or not math.isfinite(b)
        or not 0 <= b <= 1
    ):
        raise ValueError("b 必须是 0 到 1 之间的有限数值。")

    # 检查输入结构
    if not isinstance(chunk_result, dict):
        raise ValueError("输入数据必须是字典。")

    # 获取文本块列表
    chunks = chunk_result.get("chunks")

    if not isinstance(chunks, list) or not chunks:
        raise ValueError("没有可用于构建索引的文本块。")

    # 保存各文档分词后的结果
    tokenized_corpus = []

    # 保存各文档的词语数量
    document_lengths = []

    # 用于检查文本块 ID 是否重复
    chunk_ids = set()

    # 逐个处理文本块
    for index, chunk in enumerate(chunks):

        # 检查文本块格式
        if not isinstance(chunk, dict):
            raise ValueError(
                f"第 {index + 1} 个文本块的数据格式不正确。"
            )

        chunk_id = chunk.get("chunk_id")
        text = chunk.get("text")

        # 每个文本块必须有有效 ID
        if not isinstance(chunk_id, str) or not chunk_id:
            raise ValueError(
                f"第 {index + 1} 个文本块缺少有效 ID。"
            )

        # 避免不同文本块使用相同 ID
        if chunk_id in chunk_ids:
            raise ValueError(f"发现重复的文本块 ID：{chunk_id}")

        chunk_ids.add(chunk_id)

        # 检查正文内容
        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"第 {index + 1} 个文本块缺少有效文本。"
            )

        # 将当前文本块转换为词语列表
        tokens = tokenize_text(text)

        # 过滤后不能没有有效词语
        if not tokens:
            raise ValueError(
                f"第 {index + 1} 个文本块分词后没有有效词语。"
            )

        # 保存分词结果
        tokenized_corpus.append(tokens)

        # 文档长度按分词后的词语数量计算
        document_lengths.append(len(tokens))

    # N：文档总数，此处一个 Chunk 视为一个文档
    document_count = len(tokenized_corpus)

    # avgdl：所有文档的平均长度
    average_document_length = (
        sum(document_lengths) / document_count
    )

    # df：统计每个词出现于多少个不同文档
    document_frequencies = Counter()

    for tokens in tokenized_corpus:

        # 去重后统计，避免同一文档重复计数
        document_frequencies.update(set(tokens))

    # 保存每个词语的 IDF
    idf = {}

    for term, frequency in document_frequencies.items():

        # 词语出现的文档越少，通常区分能力越强
        # 使用非负 IDF 形式，避免出现负权重
        idf[term] = math.log(
            1 + (
                document_count - frequency + 0.5
            ) / (
                frequency + 0.5
            )
        )

    # 保存索引，后续查询可以重复使用
    return {
        "chunks": chunks,
        "tokenized_corpus": tokenized_corpus,
        "document_frequencies": dict(document_frequencies),
        "idf": idf,
        "document_lengths": document_lengths,
        "average_document_length": average_document_length,
        "document_count": document_count,
        "k1": float(k1),
        "b": float(b),
        "tokenizer": "jieba"
    }

# 计算BM25分数，按降序排列进行选择
def search_chunks(
    query: str,
    bm25_index: dict[str, Any],
    top_k: int = DEFAULT_CONFIG.retrieval.top_k
) -> list[dict[str, Any]]:
    """执行 BM25 检索，返回分数最高的文本块。

    参数：
        query：用户输入的问题。
        bm25_index：已经构建好的 BM25 索引。
        top_k：需要返回的结果数量。

    返回：
        按 BM25 分数降序排列的检索结果列表。
    """

    # 查询内容不能为空
    if not isinstance(query, str) or not query.strip():
        raise ValueError("查询内容不能为空。")

    # Top-K 必须是正整数
    if (
        isinstance(top_k, bool)
        or not isinstance(top_k, int)
        or top_k <= 0
    ):
        raise ValueError("top_k 必须是大于 0 的整数。")

    # 检查索引类型
    if not isinstance(bm25_index, dict):
        raise ValueError("BM25 索引格式不正确。")

    # 获取索引中的统计数据
    chunks = bm25_index.get("chunks")
    tokenized_corpus = bm25_index.get("tokenized_corpus")
    document_lengths = bm25_index.get("document_lengths")
    idf = bm25_index.get("idf")

    # 检查必要字段
    if (
        not isinstance(chunks, list)
        or not isinstance(tokenized_corpus, list)
        or not isinstance(document_lengths, list)
        or not isinstance(idf, dict)
    ):
        raise ValueError("BM25 索引缺少必要数据。")

    # 文本块、词语列表和长度必须一一对应
    if (
        not chunks
        or len(chunks) != len(tokenized_corpus)
        or len(chunks) != len(document_lengths)
    ):
        raise ValueError("BM25 索引中的文本块数量不一致。")

    # 读取 BM25 参数
    k1 = bm25_index["k1"]
    b = bm25_index["b"]

    # 获取平均文档长度
    average_document_length = bm25_index[
        "average_document_length"
    ]

    if average_document_length <= 0:
        raise ValueError("平均文档长度必须大于 0。")

    # 查询和文档使用相同的分词规则
    query_tokens = tokenize_text(query)

    if not query_tokens:
        raise ValueError("查询分词后没有有效的检索词。")

    # 只保留文档集合中出现过的查询词
    matched_terms = [
        term
        for term in query_tokens
        if term in idf
    ]

    # 查询词全部不存在时，不返回零分结果
    if not matched_terms:
        return []

    # 保存每个匹配文档的索引和分数
    scores = []

    # 依次计算查询与各文本块的 BM25 分数
    for index, tokens in enumerate(tokenized_corpus):

        # tf：统计词语在当前文档中的出现次数
        term_frequencies = Counter(tokens)

        # 当前文档的长度
        document_length = document_lengths[index]

        # 当前文档的 BM25 总分
        score = 0.0

        # 每个查询词分别贡献一部分分数
        for term in matched_terms:

            # f(t,d)：查询词在当前文档中的词频
            frequency = term_frequencies.get(term, 0)

            # 当前文档不含该词，贡献为 0
            if frequency == 0:
                continue

            # 长度归一化：减少文档长度差异的影响
            length_normalization = (
                1 - b
                + b * document_length / average_document_length
            )

            # 词频权重：出现次数增加，收益逐渐减小
            term_weight = (
                frequency * (k1 + 1)
            ) / (
                frequency + k1 * length_normalization
            )

            # IDF × 词频权重，再累加到总分
            score += idf[term] * term_weight

        # 只保留至少命中一个查询词的文档
        if score > 0:
            scores.append((index, score))

    # 按分数降序排序，相同分数保留原始顺序
    scores.sort(
        key=lambda item: item[1],
        reverse=True
    )

    results = []

    # 选择分数最高的前 Top-K 个文本块
    for rank, (index, score) in enumerate(
        scores[:top_k],
        start=1
    ):

        # 获取原始文本块信息
        chunk = chunks[index]

        # 保留来源信息，方便后续引用和评估
        results.append({
            "rank": rank,
            "chunk_id": chunk["chunk_id"],
            "document_id": chunk.get("document_id"),
            "document_filename": chunk.get("document_filename"),
            "page_number": chunk.get("page_number"),
            "text": chunk["text"],
            "score": float(score),
            "bm25_score": float(score),
            "retrieval_method": "bm25"
        })

    return results


def main() -> None:
    """读取分块 JSON，构建索引并进行交互式检索。"""

    # 接收 JSON 文件路径
    raw_path = input(
        "请输入文本分块 JSON 文件路径："
    ).strip().strip('"')

    if not raw_path:
        print("文件路径不能为空。")
        return

    # 转换为绝对路径
    input_path = Path(raw_path).expanduser().resolve()

    # 检查文件是否存在
    if not input_path.is_file():
        print(f"文件不存在：{input_path}")
        return

    # 只接受 JSON 文件
    if input_path.suffix.lower() != ".json":
        print("输入文件必须是 JSON 文件。")
        return

    try:
        # 读取 JSON 并转换为 Python 对象
        chunk_result = json.loads(
            input_path.read_text(encoding="utf-8")
        )

        # 核心模块要求输入为字典
        if not isinstance(chunk_result, dict):
            raise ValueError("JSON 顶层数据必须是字典。")

        # 构建 BM25 索引
        bm25_index = build_bm25_index(chunk_result)

    except (ValueError, OSError) as error:
        print(f"索引构建失败：{error}")
        return

    # 输出索引的基本统计信息
    print("\nBM25 索引构建完成。")
    print(f"文档数量：{bm25_index['document_count']}")
    print(f"词语数量：{len(bm25_index['idf'])}")
    print(
        f"平均文档长度："
        f"{bm25_index['average_document_length']:.2f}"
    )

    # 获取用户的问题
    query = input("\n请输入检索问题：").strip()

    # 获取需要返回的结果数量
    raw_top_k = input(
        "返回前几个结果（默认 5）："
    ).strip()

    try:
        # 未填写 Top-K 时使用统一配置的默认值
        top_k = (
            int(raw_top_k)
            if raw_top_k
            else DEFAULT_CONFIG.retrieval.top_k
        )

        # 调用 BM25 检索函数
        results = search_chunks(
            query=query,
            bm25_index=bm25_index,
            top_k=top_k
        )

    except (ValueError, TypeError) as error:
        print(f"检索失败：{error}")
        return

    # 无关键词匹配时可能返回空列表
    if not results:
        print("没有找到匹配的文本块。")
        return

    # 展示检索结果及其来源
    print("\n========== BM25 检索结果 ==========")

    for result in results:

        print(f"\n排名：{result['rank']}")
        print(f"BM25 分数：{result['bm25_score']:.4f}")
        print(f"文本块编号：{result['chunk_id']}")
        print(f"来源文档：{result['document_filename']}")
        print(f"页码：第 {result['page_number']} 页")
        print(f"正文：{result['text']}")


if __name__ == "__main__":
    main()
