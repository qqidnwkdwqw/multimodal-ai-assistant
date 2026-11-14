
"""测试 SQLite 文档注册表。"""

import pytest

from src.document_store.document_registry import DocumentRegistry


def make_manifest(document_id="a" * 32):
    """创建合法的 Manifest 测试数据。"""

    return {
        "document_id": document_id,
        "original_filename": "sample.pdf",
        "stored_filename": f"{document_id}_sample.pdf",
        "sha256": "0" * 64,
        "imported_at": "2026-11-13T00:00:00+00:00",
        "status": "completed",
        "page_count": 2,
        "chunk_count": 4,
        "settings": {
            "chunk_size": 500,
            "overlap": 80,
            "model_name": "BAAI/bge-small-zh-v1.5",
            "device": "cpu",
            "batch_size": 8,
        },
    }


def test_register_and_get_document(tmp_path):
    """测试文档登记和单条查询。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    manifest = make_manifest()

    assert registry.register_document(manifest) is True

    document = registry.get_document(
        manifest["document_id"]
    )

    assert document is not None
    assert document["original_filename"] == "sample.pdf"
    assert document["page_count"] == 2
    assert document["chunk_count"] == 4
    assert document["settings"]["device"] == "cpu"


def test_duplicate_registration(tmp_path):
    """测试相同文档 ID 不会重复登记。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    manifest = make_manifest()

    assert registry.register_document(manifest) is True
    assert registry.register_document(manifest) is False

    assert registry.count_documents() == 1


def test_list_documents_pagination(tmp_path):
    """测试分页查询。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    registry.register_document(make_manifest("a" * 32))
    registry.register_document(make_manifest("b" * 32))
    registry.register_document(make_manifest("c" * 32))

    first_page = registry.list_documents(
        limit=2,
        offset=0,
    )

    second_page = registry.list_documents(
        limit=2,
        offset=2,
    )

    assert len(first_page) == 2
    assert len(second_page) == 1
    assert registry.count_documents() == 3


def test_delete_document(tmp_path):
    """测试删除数据库记录。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    manifest = make_manifest()

    registry.register_document(manifest)

    document_id = manifest["document_id"]

    assert registry.delete_document(document_id) is True
    assert registry.delete_document(document_id) is False
    assert registry.get_document(document_id) is None
    assert registry.count_documents() == 0


def test_invalid_manifest(tmp_path):
    """测试非法 Manifest 被拒绝。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    with pytest.raises(ValueError):
        registry.register_document({
            "document_id": "../invalid",
        })


def test_invalid_pagination(tmp_path):
    """测试分页参数校验。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    with pytest.raises(ValueError):
        registry.list_documents(limit=0)

    with pytest.raises(ValueError):
        registry.list_documents(offset=-1)
