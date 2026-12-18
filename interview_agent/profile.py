"""用户背景与岗位方向的长期记忆。

只保存用户确认过的短资料和术语，不保存整份简历；进入 AI 校正提示词时
会被压缩成一段有限长度的上下文。公司/岗位/轮次来自每场面试的元数据，
不需要用户重复填写。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import config

LIST_FIELDS = ("stacks", "projects", "terms", "blocked")
MAX_ITEMS = 40
MAX_ITEM_CHARS = 60


def path(data_dir: str | Path | None = None) -> Path:
    return config.data_dir(data_dir) / "profile.json"


def _split_items(value: object) -> list[str]:
    raw = value if isinstance(value, list) else re.split(r"[,，、\n;；]+", str(value or ""))
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        text = str(item or "").strip()
        if not text:
            continue
        text = text[:MAX_ITEM_CHARS]
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
        if len(out) >= MAX_ITEMS:
            break
    return out


def normalize(data: dict | None) -> dict:
    source = data if isinstance(data, dict) else {}
    role_focus = str(source.get("role_focus") or "").strip()[:120]
    result = {"role_focus": role_focus}
    for field in LIST_FIELDS:
        result[field] = _split_items(source.get(field))
    result["updated_at"] = str(source.get("updated_at") or "")
    return result


def load(data_dir: str | Path | None = None) -> dict:
    p = path(data_dir)
    if p.exists():
        try:
            return normalize(json.loads(p.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            pass
    return normalize({})


def save(data_dir: str | Path | None, data: dict) -> dict:
    doc = normalize(data)
    doc["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    p = path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return doc


def parse_form(form) -> dict:
    """从网页表单取字段；允许用换行、逗号或顿号分隔。"""
    return {
        "role_focus": form.get("role_focus") or "",
        "stacks": form.get("stacks") or "",
        "projects": form.get("projects") or "",
        "terms": form.get("terms") or "",
        "blocked": form.get("blocked") or "",
    }


EXTRACT_SYSTEM = """你是面试背景信息抽取助手。只从用户提供的一段话中提取明确说到的信息，不要猜测、不要补造经历、不要改写事实。
返回严格 JSON，字段如下：
{
  "role_focus": "目标岗位方向；没提到就空字符串",
  "stacks": ["明确提到的技术栈、工具、语言"],
  "projects": ["明确提到的项目、业务、系统关键词"],
  "terms": ["明确提到的专有名词、缩写、产品名、术语的正确写法"]
}
数组去重，只保留关键词，不要写整句；没有内容的数组返回 []。"""


def extract_from_text(text: str, llm=None) -> dict:
    """用 LLM 从一段自我介绍/简历片段中抽取背景草稿。

    只返回草稿，不保存；调用方必须让用户核对后再调用 save。
    """
    source = str(text or "").strip()
    if len(source) < 10:
        raise ValueError("文本太短，至少输入一句话")
    if llm is None:
        from .llm import LLM

        llm = LLM(enabled=True)
    llm.require()
    payload = llm.chat_json(EXTRACT_SYSTEM, source[:12000])
    data = {
        "role_focus": payload.get("role_focus", ""),
        "stacks": payload.get("stacks", []),
        "projects": payload.get("projects", []),
        "terms": payload.get("terms", []),
        "blocked": [],
    }
    return normalize(data)


def _short(items: list[str], limit: int) -> str:
    return "、".join(items[:limit]) + ("…" if len(items) > limit else "")


def correction_context(profile: dict | None, meta: dict | None = None) -> str:
    """给 AI 校正的短背景；不要塞整份简历或让模型补造经历。"""
    prof = normalize(profile or {})
    meta = meta or {}
    parts: list[str] = []
    if prof.get("role_focus"):
        parts.append(f"目标岗位方向：{prof['role_focus']}。")
    company = str(meta.get("company") or "").strip()
    role = str(meta.get("role") or "").strip()
    round_ = str(meta.get("round") or "").strip()
    if company or role or round_:
        line = "本场面试：" + " / ".join(x for x in (company, role, round_) if x) + "。"
        parts.append(line)
    if prof.get("stacks"):
        parts.append(f"技术栈/关键词：{_short(prof['stacks'], 24)}。")
    if prof.get("projects"):
        parts.append(f"项目/业务关键词：{_short(prof['projects'], 16)}。")
    if prof.get("terms"):
        parts.append(f"常用正确术语：{_short(prof['terms'], 50)}。")
    if prof.get("blocked"):
        parts.append(
            f"以下词不要仅凭词形硬改（只有上下文明确是错字时才改）：{_short(prof['blocked'], 30)}。"
        )
    if not parts:
        return ""
    return "面试背景（仅用于判断术语和语境，不要据此补造事实、经历或回答）：" + " ".join(parts)
