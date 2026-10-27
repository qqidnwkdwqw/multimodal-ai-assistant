# Multimodal AI Assistant

多模态 AI 助手：解析多种格式的原始文档（PDF、图片等），为下游多模态模型处理提供结构化数据。

## 环境配置

```bash
conda env create -f environment.yml
conda activate multimodal-ai-assistant
```

## 项目结构

```
multimodal-ai-assistant/
├── configs/                 # 配置文件
├── data/
│   ├── raw/                 # 原始文档
│   └── processed/           # 解析后的数据
├── experiments/             # 实验记录与评估
├── outputs/                 # 程序输出
├── src/
│   └── document_parser/
│       ├── __init__.py
│       └── pdf_parser.py
├── tests/                   # 自动化测试
├── .gitignore
├── environment.yml          # Conda 环境定义
└── README.md
```

## 使用示例

```python
from document_parser import extract_text

text = extract_text("data/raw/example.pdf")
print(text)
```

## 测试

```bash
pytest tests/
```
