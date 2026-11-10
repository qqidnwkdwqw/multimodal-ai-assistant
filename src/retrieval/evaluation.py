
# 检索评估模块：计算三个评估指标 Recall@K、MRR 和 nDCG@K

import math

def _validate_relevance(relevant_chunks):
    """检查相关性标注是否为合法的文本块 ID 和等级。"""
    if not isinstance(relevant_chunks, dict):
        raise TypeError("relevant_chunks 必须是字典")

    if not relevant_chunks:
        raise ValueError("relevant_chunks 不能为空")

    for chunk_id, grade in relevant_chunks.items():
        if not isinstance(chunk_id, str) or not chunk_id:
            raise ValueError("文本块 ID 必须是非空字符串")

        if isinstance(grade, bool) or grade not in (1, 2):
            raise ValueError("相关等级只能是整数 1 或 2")

# 召回率 ： 找出的top_k里面跟问题相关的块的个数/所有块中跟问题相关的块的个数
def recall_at_k(retrieved_ids, relevant_chunks, k):
    """计算前 k 个检索结果找回的相关文本块比例。"""
    _validate_relevance(relevant_chunks)

    if not isinstance(retrieved_ids, list):
        raise TypeError("retrieved_ids 必须是列表")

    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("k 必须是正整数")

    retrieved_top_k = retrieved_ids[:k]
    relevant_ids = set(relevant_chunks)

    found_ids = set(retrieved_top_k) & relevant_ids

    return len(found_ids) / len(relevant_ids)

# MRR：在系统按余弦相似度从高到低排序的列表中，第一个命中的（人工标注为相关的）块的排名的倒数
def reciprocal_rank(retrieved_ids, relevant_chunks):
    _validate_relevance(relevant_chunks)

    if not isinstance(retrieved_ids, list):
        raise TypeError("retrieved_ids 必须是列表")

    relevant_ids = set(relevant_chunks)

    for rank, chunk_id in enumerate(retrieved_ids, start=1):
        if chunk_id in relevant_ids:
            return 1.0 / rank

    return 0.0

# 综合衡量检索结果排序质量 ： 综合衡量检索结果排序质量：既要能找到相关的内容，
# 还要保证相关程度越高的结果排名越靠前，同时会区分高相关和一般相关的价值差异，
# 不会把不同相关程度的结果同等计算
def ndcg_at_k(retrieved_ids, relevant_chunks, k):
    """根据相关等级和排序位置计算 nDCG@K。"""
    _validate_relevance(relevant_chunks)

    if not isinstance(retrieved_ids, list):
        raise TypeError("retrieved_ids 必须是列表")

    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("k 必须是正整数")

    # 根据检索顺序计算实际 DCG
    dcg = 0.0

    for rank, chunk_id in enumerate(retrieved_ids[:k], start=1):
        grade = relevant_chunks.get(chunk_id, 0)
        gain = 2 ** grade - 1
        dcg += gain / math.log2(rank + 1)

    # 将相关等级从高到低排列，计算理想 IDCG
    ideal_grades = sorted(
        relevant_chunks.values(),
        reverse=True
    )[:k]

    idcg = 0.0

    for rank, grade in enumerate(ideal_grades, start=1):
        gain = 2 ** grade - 1
        idcg += gain / math.log2(rank + 1)

    if idcg == 0:
        return 0.0

    return dcg / idcg


def evaluate_query(retrieved_ids, relevant_chunks, k=5):
    """计算单个查询的全部检索评估指标。"""
    return {
        f"recall@{k}": recall_at_k(
            retrieved_ids, relevant_chunks, k
        ),
        "mrr": reciprocal_rank(
            retrieved_ids, relevant_chunks
        ),
        f"ndcg@{k}": ndcg_at_k(
            retrieved_ids, relevant_chunks, k
        )
    }

# 调用evaluate_query批量查询，计算整个评估集的指标，并返回各查询结果和平均值
def evaluate_dataset(retrieval_results, evaluation_queries, k=5):
    if not isinstance(retrieval_results, dict):
        raise TypeError("retrieval_results 必须是字典")

    if not isinstance(evaluation_queries, list) or not evaluation_queries:
        raise ValueError("evaluation_queries 必须是非空列表")

    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("k 必须是正整数")

    query_results = []

    for item in evaluation_queries:
        query_id = item["query_id"]
        query = item["query"]
        relevant_chunks = item["relevant_chunks"]

        if query_id not in retrieval_results:
            raise ValueError(f"缺少查询 {query_id} 的检索结果")

        metrics = evaluate_query(
            retrieval_results[query_id],
            relevant_chunks,
            k
        )

        query_results.append({
            "query_id": query_id,
            "query": query,
            **metrics
        })

    metric_names = [
        f"recall@{k}",
        "mrr",
        f"ndcg@{k}"
    ]

    average_metrics = {
        name: sum(item[name] for item in query_results)
        / len(query_results)
        for name in metric_names
    }

    return {
        "query_count": len(query_results),
        "k": k,
        "query_results": query_results,
        "average_metrics": average_metrics
    }
