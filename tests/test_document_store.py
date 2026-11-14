
"""测试文档文件存储模块。"""

import json

import pytest

from src.document_store.document_store import DocumentStore


def prepare_document(tmp_path):
    """创建一份模拟的已导入文档。"""

    document_id = "a" * 32
    filename = f"{document_id}_sample.pdf"

    raw_root = tmp_path / "raw"
    processed_root = tmp_path / "processed"

    document_dir = processed_root / document_id

    raw_root.mkdir()
    document_dir.mkdir(parents=True)

    (raw_root / filename).write_bytes(b"fake pdf")

    manifest = {
        "document_id": document_id,
        "stored_filename": filename,
        "status": "completed",
    }

    (document_dir / "manifest.json").write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )

    chunks = {
        "chunk_count": 1,
        "chunks": [
            {
                "chunk_id": f"{document_id}:p1:c1",
                "text": "测试文本",
            }
        ],
    }

    (document_dir / "chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False),
        encoding="utf-8",
    )

    store = DocumentStore(
        raw_root=raw_root,
        processed_root=processed_root,
    )

    return store, document_id, filename


def test_read_manifest(tmp_path):
    """测试读取 Manifest。"""

    store, document_id, _ = prepare_document(tmp_path)

    manifest = store.read_manifest(document_id)

    assert manifest["document_id"] == document_id
    assert manifest["status"] == "completed"


def test_load_artifact(tmp_path):
    """测试读取文本块 JSON。"""

    store, document_id, _ = prepare_document(tmp_path)

    result = store.load_artifact(
        document_id,
        "chunks.json",
    )

    assert result["chunk_count"] == 1
    assert result["chunks"][0]["text"] == "测试文本"


def test_list_manifests(tmp_path):
    """测试扫描已有 Manifest。"""

    store, document_id, _ = prepare_document(tmp_path)

    manifests = store.list_manifests()

    assert len(manifests) == 1
    assert manifests[0]["document_id"] == document_id


def test_delete_document_files(tmp_path):
    """测试删除原始 PDF 和处理目录。"""

    store, document_id, filename = prepare_document(tmp_path)

    result = store.delete_document(
        document_id,
        filename,
    )

    assert result["raw_file_deleted"] is True
    assert result["processed_dir_deleted"] is True

    assert not (store.raw_root / filename).exists()
    assert not store.get_document_dir(document_id).exists()


def test_reject_invalid_document_id(tmp_path):
    """测试拒绝路径遍历形式的文档 ID。"""

    store = DocumentStore(
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    with pytest.raises(ValueError):
        store.get_document_dir("../outside")


def test_reject_unsupported_artifact(tmp_path):
    """测试拒绝读取未授权的文件类型。"""

    store, document_id, _ = prepare_document(tmp_path)

    with pytest.raises(ValueError):
        store.load_artifact(
            document_id,
            "../outside.json",
        )


def test_reject_invalid_stored_filename(tmp_path):
    """测试删除时拒绝非法归档文件名。"""

    store, document_id, _ = prepare_document(tmp_path)

    with pytest.raises(ValueError):
        store.delete_document(
            document_id,
            "../outside.pdf",
        )
