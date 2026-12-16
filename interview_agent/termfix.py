"""规则级技术术语校正，不调用大模型。

只修正“明显的转写别名”，不猜测语义、不改句子结构。人工确认仍以 02 文档为准。
"""
from __future__ import annotations

import re

# canonical -> 常见 ASR 误写。匹配按大小写不敏感、英文词边界处理。
DEFAULT_TERMS: dict[str, list[str]] = {
    "PgSQL": ["pgcircle", "pgcircule", "pg circle", "pg circule", "pg sql", "pgsql", "postgresql", "postgres", "pg"],
    "Agent": ["agent", "engine"],
    "ES": ["es"],
    "JS": ["js", "gs"],
    "NestJS": ["nasa js", "nasa gs", "nest js", "nestjs"],
    "MinerU": ["mail.io", "manon u", "miner u"],
    "RAG": ["rag", "lag"],
    "父块": ["付款", "复块", "副块", "副款", "复款"],
    "父chunk": ["复chunk", "副chunk"],
    "子块": ["纸块"],
    "向量": ["项链"],
    "去重": ["去从"],
    "精排": ["金牌"],
    "倒数排名融合": ["找出排名融合", "导致排名融合"],
    "技术栈": ["技术战", "技术站"],
    "列名": ["列明"],
    "图谱": ["toop"],
    "chunk": ["券口", "chank"],
}


def _pattern(alias: str) -> re.Pattern:
    # 英文边界使用 ASCII 字母判断，兼容中文夹英文（Python 的 \b 会把中文当单词字符）。
    return re.compile(
        r"(?<![A-Za-z])" + re.escape(alias).replace(r"\ ", r"\s+") + r"(?![A-Za-z])",
        re.IGNORECASE,
    )


def apply_terms(text: str) -> tuple[str, dict]:
    """按固定词典修正术语；返回新文本和替换计数。"""
    stats = {"term_replacements": 0}
    out = text
    for canonical, aliases in DEFAULT_TERMS.items():
        for alias in aliases:
            out, n = _pattern(alias).subn(canonical, out)
            stats["term_replacements"] += n
    return out, stats


def hotwords() -> str:
    """给 Whisper 的热词提示；只影响识别偏置，不改动转写结果。"""
    return (
        "PgSQL, PostgreSQL, Agent, ES, Elasticsearch, JS, JavaScript, MinerU, "
        "Redis, RAG, LangChain, LangGraph, ReAct, Plan, OCR, PaddleOCR, Trace, "
        "Token, Schema, DAG, SOP, MySQL, MongoDB, Docker, Kubernetes, Python, Java, C++"
    )
