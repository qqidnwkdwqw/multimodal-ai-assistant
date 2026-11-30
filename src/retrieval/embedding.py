
# 调用底层embedding模型求出每个块的向量，并将向量保存到每个块的信息字典中
import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from src.config import DEFAULT_CONFIG


# 模型配置：统一从 config 模块读取，方便集中管理
MODEL_NAME = DEFAULT_CONFIG.embedding.model_name
DEVICE = DEFAULT_CONFIG.embedding.device
BATCH_SIZE = DEFAULT_CONFIG.embedding.batch_size


# 加载 Embedding 模型
def load_embedding_model(
    model_name: str = MODEL_NAME,  # 预训练模型名称，也可以替换成其他模型
    device: str = DEVICE,          # 模型运行设备，例如 cpu 或 cuda
) -> SentenceTransformer:
    # 检查必要参数，避免模型加载时出现难以理解的错误
    if not model_name.strip():
        raise ValueError("模型名称不能为空。")

    if not device.strip():
        raise ValueError("运行设备不能为空。")

    # 如果指定 NVIDIA GPU，但当前 PyTorch 无法使用 CUDA，则提前报错
    # 当前默认使用 CPU，因此不会触发这项检查
    if device.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("当前 PyTorch 无法使用 CUDA，请检查 GPU 环境。")

    print(f"正在加载 Embedding 模型：{model_name}")
    print(f"运行设备：{device}")

    # 第一次运行时会下载模型文件，之后通常可以使用本地缓存
    model = SentenceTransformer(model_name, device=device)

    print("模型加载完成。")

    return model

# 文本块生成对应的向量，返回二维数组，每一行为每一文本块对应的向量（所有文本块一起生成向量）
def encode_texts(
    texts: list[str],                      # 需要转换为向量的文本列表
    model: SentenceTransformer,            # 已经加载好的 Embedding 模型
    batch_size: int = BATCH_SIZE,           # 每批处理多少条文本
) -> np.ndarray:
    # 检查输入数据和批处理参数
    if not isinstance(texts, list):
        raise ValueError("texts 必须是列表。")

    if batch_size <= 0:
        raise ValueError("batch_size 必须大于 0。")

    # any([False, True, False])==true（有一个为true则为true）
    if any(not isinstance(text, str) for text in texts):
        raise ValueError("文本列表中的每一项都必须是字符串。")

    # 没有文本时返回空数组，避免调用模型进行无意义的计算
    if not texts:
        dimension = model.get_embedding_dimension()
        if dimension is None:
            raise ValueError("无法获取模型的向量维度。")

        return np.empty((0, dimension), dtype=np.float32)

    print(f"开始向量化，共 {len(texts)} 条文本。")

    # 文本块转向量，embeddings是一个二维数组，对应每个块的向量
    embeddings = model.encode(
        texts,   # 传入文本分块内容列表（只要每块文本内容）
        batch_size=batch_size,
        show_progress_bar=True,  # 显示进度条
        convert_to_numpy=True,  # 返回 NumPy 数组，方便后续保存和计算
        normalize_embeddings=(
            DEFAULT_CONFIG.embedding.normalize_embeddings
        ),
    )

    # 统一转换为 float32，减少向量存储空间
    embeddings = np.asarray(embeddings, dtype=np.float32)

    print(f"向量化完成，向量形状：{embeddings.shape}")

    return embeddings

def embed_chunks(
    chunk_result: dict[str, Any],          # 文本分块模块生成的完整结果字典
    model: SentenceTransformer,            # 已加载的 Embedding 模型
    model_name: str = MODEL_NAME,           # 记录本次使用的模型名称
    batch_size: int = BATCH_SIZE,           # 控制向量化时的批处理数量
) -> dict[str, Any]:

    # 获取原始文档信息和文本块列表
    document = chunk_result.get("document")
    chunks = chunk_result.get("chunks")   # 块列表
    chunk_settings = chunk_result.get("chunk_settings", {})

    if not isinstance(document, dict) or not isinstance(chunks, list):
        raise ValueError("输入数据缺少有效的 document 或 chunks。")

    if not isinstance(chunk_settings, dict):
        raise ValueError("chunk_settings 必须是字典。")

    # 提取每个文本块的正文，准备统一进行向量化
    texts = []

    # 同时遍历列表索引和值（块号和每一块信息字典）
    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            raise ValueError(f"第 {index + 1} 个文本块的数据格式不正确。")

        text = chunk.get("text")

        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"第 {index + 1} 个文本块没有有效文本。")

        texts.append(text)

    # 调用向量化函数，得到与文本块一一对应的向量
    embeddings = encode_texts(
        texts=texts,
        model=model,
        batch_size=batch_size,
    )

    # 将向量重新添加到对应的文本块中
    # zip 会按照相同位置配对，保证文本和向量不会错位
    embedded_chunks = []

    for chunk, embedding in zip(chunks, embeddings):
        # 使用字典展开保留原有信息，只增加 embedding 字段
        embedded_chunk = {
            **chunk,  # 字典解包：chunk字典里面的键值对直接拿过来
            "embedding": embedding.tolist(),  # numpy数组转python列表，能够存为json
        }

        # 原本块包含的信息不变，再加上块的向量信息
        embedded_chunks.append(embedded_chunk)

    # 获取实际向量维度（二维数组列数），不在代码中手动写死
    embedding_dimension = embeddings.shape[1]

    # 整理完整的向量化结果，并记录本次实验使用的配置
    return {
        "document": document,
        "chunk_settings": chunk_settings,
        "embedding_info": {
            "model_name": model_name,
            "device": str(model.device),
            "batch_size": batch_size,
            "normalize_embeddings": (
                DEFAULT_CONFIG.embedding.normalize_embeddings
            ),
            "embedding_dimension": embedding_dimension,
        },
        "chunk_count": len(embedded_chunks),
        "chunks": embedded_chunks,  # 加了块的向量列表信息
    }


def main() -> None:
    # 输入之前生成的文本分块 JSON 文件路径
    raw_path = input("请输入文本分块 JSON 文件路径：").strip().strip('"')
    input_path = Path(raw_path).expanduser().resolve()

    # 检查文件是否存在以及扩展名是否正确
    if not input_path.is_file():
        print(f"文件不存在：{input_path}")
        return

    if input_path.suffix.lower() != ".json":
        print("输入文件必须是 JSON 文件。")
        return

    # 先读取和检查数据，避免输入文件无效时加载整个模型
    try:
        chunk_result = json.loads(
            input_path.read_text(encoding="utf-8")
        )
    except (json.JSONDecodeError, OSError) as error:
        print(f"读取文件失败：{error}")
        return

    if not isinstance(chunk_result, dict):
        print("JSON 顶层数据必须是字典。")
        return

    # 加载模型并执行向量化
    try:
        model = load_embedding_model()
        result = embed_chunks(
            chunk_result=chunk_result,
            model=model,
        )
    except (ValueError, RuntimeError, OSError) as error:
        print(f"向量化失败：{error}")
        return

    # 在原文件旁边生成新的 JSON，不覆盖原始分块结果
    output_path = input_path.with_name(
        f"{input_path.stem}_embeddings.json"
    )

    try:
        output_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError as error:
        print(f"保存文件失败：{error}")
        return

    print(f"向量化完成，共处理 {result['chunk_count']} 个文本块。")
    print(f"向量维度：{result['embedding_info']['embedding_dimension']}")
    print(f"结果已保存到：{output_path}")


if __name__ == "__main__":
    main()
