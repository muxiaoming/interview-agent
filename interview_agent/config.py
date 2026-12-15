"""路径与运行配置。

所有路径都可以通过 INTERVIEW_DATA_DIR 覆盖，便于测试和迁移。
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """极简 .env 读取：KEY=VALUE，不覆盖已有环境变量。"""
    p = ROOT / ".env"
    if not p.exists():
        return
    try:
        for raw in p.read_text(encoding="utf-8").splitlines():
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
