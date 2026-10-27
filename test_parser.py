import json
from src.document_parser.pdf_parser import parse_pdf

if __name__ == "__main__":
    pdf_path = input("请输入 PDF 路径：").strip().strip('"')

    result = parse_pdf(pdf_path)

    print("文档信息：")
    print(json.dumps(result["document"], ensure_ascii=False, indent=2))

    print("\n逐页解析统计：")
    for page in result["pages"]:
        print(
            f"第 {page['page_number']} 页："
            f"{page['char_count']} 个字符，"
            f"是否为空：{page['is_empty']}"
        )
        print(page["text"][:200])
        print("-" * 50)
