"""路径与运行配置。

所有路径都可以通过 INTERVIEW_DATA_DIR 覆盖，便于测试和迁移。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """极简 .env 读取：KEY=VALUE，不覆盖已有环境变量。"""
    p = ROOT / ".env"
    if not p.exists():
        return
    try:
        # Windows 记事本可能保存 BOM；utf-8-sig 否则会把第一行 key 变成 "\ufeffLLM_API_KEY"。
        for raw in p.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except Exception:
        pass


_load_dotenv()

DEFAULT_DATA_DIR = Path(os.environ.get("INTERVIEW_DATA_DIR", ROOT / "data")).expanduser()
DEFAULT_ASR_MODEL = os.environ.get("INTERVIEW_ASR_MODEL", "large-v3")


def data_dir(override: str | Path | None = None) -> Path:
    p = Path(override).expanduser() if override else DEFAULT_DATA_DIR
    p.mkdir(parents=True, exist_ok=True)
    return p


def sessions_dir(override: str | Path | None = None) -> Path:
    p = data_dir(override) / "sessions"
    p.mkdir(parents=True, exist_ok=True)
    return p


def raw_dir(override: str | Path | None = None) -> Path:
    p = data_dir(override) / "raw"
    p.mkdir(parents=True, exist_ok=True)
    return p


def cross_dir(override: str | Path | None = None) -> Path:
    p = data_dir(override) / "cross"
    p.mkdir(parents=True, exist_ok=True)
    return p


# LLM 配置在 llm.py 中按调用时读取，方便 .env / 环境变量切换。
LLM_DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
LLM_DEFAULT_MODEL = "deepseek-chat"

REPORT_MODES = ("ai", "rules")


def report_mode() -> str:
    """报告模式：ai（默认，必须调用 LLM）或 rules（仅调试用的规则版）。"""
    mode = os.environ.get("INTERVIEW_REPORT_MODE", "ai").strip().lower()
    if mode not in REPORT_MODES:
        raise ValueError(f"INTERVIEW_REPORT_MODE 只能是 ai 或 rules，当前为 {mode!r}")
    return mode


def ai_correction_enabled() -> bool:
    """是否让 LLM 在转写后做术语/同音字校正。"""
    raw = os.environ.get("INTERVIEW_AI_CORRECTION", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def hallucination_audit_enabled() -> bool:
    """是否对低置信度 ASR 段做 LLM 上下文幻觉审计；免费版可关闭以省调用。"""
    raw = os.environ.get("INTERVIEW_HALLUCINATION_AUDIT", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def glossary_terms() -> list[str]:
    """领域词表，逗号/换行分隔；只用于提示 LLM，不做硬替换。"""
    raw = os.environ.get("INTERVIEW_GLOSSARY", "")
    return [x.strip() for x in re.split(r"[,，\n]", raw) if x.strip()]


def hotwords() -> str:
    """Whisper 热词；只用于识别偏置，默认包含常见技术面试术语。"""
    from .termfix import hotwords as default_hotwords

    raw = os.environ.get("INTERVIEW_HOTWORDS", "").strip()
    return raw or default_hotwords()
