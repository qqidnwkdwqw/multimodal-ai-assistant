# 将parse_pdf() 提取的文本保存为json格式
import json
from pathlib import Path

from src.document_parser.pdf_parser import parse_pdf


def save_parsed_pdf(pdf_path: str | Path) -> Path:
    """解析 PDF，并将结果保存为 JSON 文件。"""
    result = parse_pdf(pdf_path)

    # 创建/确定父目录
    output_dir = Path("data/processed")
    output_dir.mkdir(parents=True, exist_ok=True)  # 父目录不存在时一并创建，目录已存在时不报错

    # json文件路径
    input_path = Path(pdf_path)  # 传进来的是 str 转为Path对象
    output_path = output_dir / f"{input_path.stem}.json"

    json_text = json.dumps(result, ensure_ascii=False, indent=2)  # python对象转为json字符串：保留中文，每行2缩进
    output_path.write_text(json_text, encoding="utf-8")  # 将转换后的json文本写入json文件

    return output_path


def main() -> None:
    """从终端读取 PDF 路径并执行保存。"""
    pdf_path = input("请输入 PDF 文件路径：").strip().strip('"')

    try:
        output_path = save_parsed_pdf(pdf_path)
        print(f"解析结果已保存到：{output_path}")
    except (FileNotFoundError, ValueError) as error:
        print(f"处理失败：{error}")


if __name__ == "__main__":
    main()
