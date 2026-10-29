import json
from pathlib import Path

import pymupdf
import pytest

from src.document_parser.pdf_parser import parse_pdf
from src.document_parser.save_parsed_pdf import save_parsed_pdf

# 装饰器：后面入参直接传函数名sample_pdf得到测试pdf
@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    """创建一份临时 PDF，供测试使用。"""
    pdf_path = tmp_path / "sample.pdf"  # 临时路径

    # 生成一页包含简单英文文本的 PDF，避免依赖外部测试文件
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "PDF parser test")
        doc.save(pdf_path)

    return pdf_path

# parse_pdf内容检验
def test_parse_pdf_extracts_text(sample_pdf: Path) -> None:
    """验证 PDF 文本提取及页面信息是否正确。"""
    result = parse_pdf(sample_pdf)

    assert result["document"]["filename"] == "sample.pdf"
    assert result["document"]["page_count"] == 1
    assert len(result["pages"]) == 1

    page = result["pages"][0]  # 一个字典
    assert page["page_number"] == 1
    assert "PDF parser test" in page["text"]
    assert page["char_count"] == len(page["text"])
    assert page["is_empty"] is False

# 检查错误路径是否抛出FileNotFoundError
def test_parse_pdf_missing_file(tmp_path: Path) -> None:
    """故意构造一个不存在的文件路径，再检查解析器是否抛出了预期异常"""
    missing_path = tmp_path / "missing.pdf"

    with pytest.raises(FileNotFoundError):
        parse_pdf(missing_path)

# 检查json文件能否正常保存、检查转换后的json文本内容
def test_save_parsed_pdf_creates_json(
    sample_pdf: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证解析结果能保存为 JSON，并重新读取。"""
    # 将当前工作目录切换到临时目录，避免测试污染项目数据
    monkeypatch.chdir(tmp_path)

    output_path = save_parsed_pdf(sample_pdf)

    assert output_path.is_file()

    # 检验json文本内容
    result = json.loads(output_path.read_text(encoding="utf-8"))

    assert result["document"]["filename"] == "sample.pdf"
    assert result["document"]["page_count"] == 1
    assert "PDF parser test" in result["pages"][0]["text"]