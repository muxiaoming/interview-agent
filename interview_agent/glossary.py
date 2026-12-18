"""跨面试积累的术语词库（LLM 校准时发现，供后续校正参考）。

词库只保存“误写 -> 正确写法”，不直接做全文硬替换；它进入提示词，
由模型结合上下文判断，避免把正常的“付款”改错成“父块”等。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import config

# 明确不能被当成“ASR 误写”自动启用的词对：要么两边都是合法术语/翻译/缩写，
# 要么是用户已经指出的误判。它们不进入候选，必要时显示为 blocked。
NEVER_TRUST = {
    ("js", "ts"),
    ("context precision", "上下文精度"),
    ("倒数排名融合", "rrf融合"),
    ("摩塔社区", "modelscope社区"),
    ("enginetik", "nestjs"),
    ("浪大模型", "langchain"),
    ("c的", "code的"),
    ("engineer的开发", "工程的开发"),
    ("engineer", "agent"),
    ("lead and act", "react"),
    ("lukos", "recall"),
    ("locale", "context precision"),
}


def never_trusted(wrong: str, right: str) -> bool:
    return (str(wrong or "").strip().lower(), str(right or "").strip().lower()) in NEVER_TRUST


def path(data_dir: str | Path | None = None) -> Path:
    return config.data_dir(data_dir) / "glossary.json"


def load(data_dir: str | Path | None = None) -> dict:
    p = path(data_dir)
    if p.exists():
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                doc.setdefault("entries", [])
                return doc
        except Exception:  # noqa: BLE001
            pass
    return {"entries": [], "updated_at": ""}


def save(data_dir: str | Path | None, doc: dict) -> None:
    doc["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    p = path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _find(doc: dict, wrong: str) -> dict | None:
    key = wrong.strip().lower()
    for item in doc.get("entries", []):
        if str(item.get("wrong", "")).strip().lower() == key:
            return item
    return None


def entries(data_dir: str | Path | None = None) -> list[dict]:
    return list(load(data_dir).get("entries", []))


def terms(data_dir: str | Path | None = None) -> list[str]:
    """返回已确认、可放进提示词的术语。候选词不自动进入提示词，避免把“JS”改成“TS”。"""
    doc = load(data_dir)
    out: list[str] = []
    for item in doc.get("entries", []):
        right = str(item.get("right") or "").strip()
        if item.get("status") == "trusted" and right and right not in out:
            out.append(right)
    return out


def blocked(data_dir: str | Path | None = None) -> list[str]:
    """用户明确标记为“不要仅凭词形硬改”的词。"""
    out: list[str] = []
    for item in load(data_dir).get("entries", []):
        wrong = str(item.get("wrong") or "").strip()
        if item.get("status") == "blocked" and wrong and wrong not in out:
            out.append(wrong)
    return out


def set_status(data_dir: str | Path | None, wrong: str, status: str) -> bool:
    """把候选术语设为 trusted / blocked / candidate。"""
    if status not in {"candidate", "trusted", "blocked"}:
        raise ValueError("术语状态只能是 candidate / trusted / blocked")
    doc = load(data_dir)
    item = _find(doc, wrong)
    if item is None:
        return False
    item["status"] = status
    item["reviewed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    save(data_dir, doc)
    return True


def delete_entry(data_dir: str | Path | None, wrong: str) -> bool:
    doc = load(data_dir)
    key = wrong.strip().lower()
    kept = [item for item in doc.get("entries", []) if str(item.get("wrong", "")).strip().lower() != key]
    if len(kept) == len(doc.get("entries", [])):
        return False
    doc["entries"] = kept
    save(data_dir, doc)
    return True


def add_manual(data_dir: str | Path | None, wrong: str, right: str) -> dict | None:
    """用户手工添加并确认的词条。"""
    wrong = str(wrong or "").strip()[:40]
    right = str(right or "").strip()[:40]
    if len(wrong) < 2 or not right or wrong.lower() == right.lower():
        return None
    doc = load(data_dir)
    item = _find(doc, wrong)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    if item is None:
        item = {
            "wrong": wrong,
            "right": right,
            "count": 1,
            "sessions": [],
            "source": "user",
            "status": "trusted",
            "created_at": now,
        }
        doc.setdefault("entries", []).append(item)
    else:
        item["right"] = right
        item["status"] = "trusted"
        item["source"] = "user"
        item["updated_at"] = now
    save(data_dir, doc)
    return item


def add_suggestions(
    data_dir: str | Path | None,
    suggestions: list[dict],
    session_id: str,
) -> list[dict]:
    """合并模型提出的术语修正；返回本次实际新增/更新的条目。"""
    doc = load(data_dir)
    entries: list[dict] = doc.setdefault("entries", [])
    by_key = {str(e.get("wrong", "")).strip().lower(): e for e in entries}
    changed: list[dict] = []
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    for raw in suggestions:
        wrong = str(raw.get("wrong") or raw.get("from") or "").strip()
        right = str(raw.get("right") or raw.get("to") or "").strip()
        if not wrong or not right or wrong.lower() == right.lower():
            continue
        if never_trusted(wrong, right):
            continue
        if len(wrong) < 2:
            # 单字词误改风险太高（例如“业→应用”），不进入候选词库。
            continue
        if len(wrong) > 40 or len(right) > 40 or "\n" in wrong or "\n" in right:
            continue
        key = wrong.lower()
        entry = by_key.get(key)
        if entry is None:
            entry = {
                "wrong": wrong,
                "right": right,
                "count": 1,
                "sessions": [session_id],
                "source": "llm",
                "status": "candidate",
                "created_at": now,
            }
            entries.append(entry)
            by_key[key] = entry
        else:
            entry["right"] = right
            entry["count"] = int(entry.get("count", 0)) + 1
            sessions = entry.setdefault("sessions", [])
            if session_id not in sessions:
                sessions.append(session_id)
            entry["updated_at"] = now
        changed.append(entry)
    if changed:
        doc["updated_at"] = now
        p = path(data_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return changed
