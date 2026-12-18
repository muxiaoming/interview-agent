"""用 LLM 二审术语候选：只保留真正的 ASR 误识别，自动挡掉同义/翻译/扩展。"""
from __future__ import annotations

import json
from pathlib import Path

from . import config, glossary

SYSTEM = """你是面试转写术语审核员。逐条判断“误写 → 候选正确”是否真的是语音识别错误。

verdict 只能取：
- fix：原文在上下文里很可能是同音/近音/漏字/听错的 ASR 错误，候选是同一概念的最小改正。
- valid：两边都是合法术语、产品名、同义表达、缩写扩展或中英翻译，或者只是把话换一种正确说法。这类不应算“误写纠正”。
- unsure：上下文不足，不能判断。

重要规则：
1. 不要因为候选词在术语表里就认为原文错。JS/TS、Java/Go、React/ReAct、RRF/倒数排名融合、Context Precision/上下文精度、ModelScope/摩塔社区都可能同时合法。
2. 把 X 改成 X社区、X融合、中文译名、英文全称、大小写变体，或另一个术语：判 valid。以下例子必须判 valid：
   - JS → TS（两者都是合法技术）
   - Context Precision → 上下文精度（翻译）
   - 倒数排名融合 → RRF融合（缩写展开）
   - 摩塔社区 → ModelScope社区（名称变体）
   - Engineer → Agent（Engineer 本身是合法词）
   - LUKOS → Recall、AH → AI、lead and act → ReAct、C的 → Code的（没有证据证明是误识别）
3. 只有语音形态接近、上下文里原词明显讲不通，才判 fix；不清楚就 unsure。
4. 单个字母、大小写、标点差异不要判 fix。
5. 不要为了“统一措辞”或“看起来更专业”而判 fix。
6. reason 用一句中文说明依据，必须提到上下文里的实际证据；没有上下文就写“上下文不足”。

输出严格 JSON：{"reviews":[{"id":0,"verdict":"fix|valid|unsure","reason":"..."}]}，每个输入 id 都必须出现。"""


def _session_dirs(data_dir: str | Path | None) -> list[Path]:
    base = config.data_dir(data_dir) / "sessions"
    if not base.exists():
        return []
    return sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)


def _contexts(entry: dict, data_dir: str | Path | None) -> list[str]:
    """在原始/校正稿中找候选词或正确词出现的句子，最多 3 条。"""
    wrong = str(entry.get("wrong") or "")
    right = str(entry.get("right") or "")
    wanted = {w.lower() for w in (wrong, right) if w}
    sessions = set(str(x) for x in (entry.get("sessions") or []))
    found: list[str] = []
    for d in _session_dirs(data_dir):
        if sessions and d.name not in sessions:
            continue
        for name in ("transcript.corrected.json", "transcript.raw.json"):
            p = d / name
            if not p.exists():
                continue
            try:
                doc = json.loads(p.read_text(encoding="utf-8-sig"))
            except Exception:  # noqa: BLE001
                continue
            segments = doc.get("segments") or []
            for i, seg in enumerate(segments):
                text = str(seg.get("text") or "")
                low = text.lower()
                if not any(w in low for w in wanted):
                    continue
                start = seg.get("start")
                snippet = text.strip()[:260]
                item = f"{d.name} / {name} / [{start}] {snippet}"
                if item not in found:
                    found.append(item)
                if len(found) >= 3:
                    return found
    return found


def review_entries(data_dir: str | Path | None, llm, entries: list[dict]) -> dict:
    """调用 LLM 审核给定条目；返回统计。调用方负责决定 audit 范围。"""
    candidates = []
    for entry in entries:
        if entry.get("source") == "user":
            continue
        candidates.append(
            {
                "id": len(candidates),
                "wrong": str(entry.get("wrong") or ""),
                "right": str(entry.get("right") or ""),
                "contexts": _contexts(entry, data_dir),
            }
        )
    if not candidates:
        return {"reviewed": 0, "fix": 0, "valid": 0, "unsure": 0, "errors": 0}
    reviews: dict[int, dict] = {}
    errors: list[str] = []
    batch_size = 16
    for start in range(0, len(candidates), batch_size):
        batch = candidates[start : start + batch_size]
        user = (
            "请审核以下术语候选。返回严格 JSON。\n\n"
            + json.dumps({"terms": batch}, ensure_ascii=False)
        )
        try:
            data = llm.chat_json(SYSTEM, user)
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc)[:200])
            continue
        for item in data.get("reviews") or []:
            try:
                idx = int(item.get("id"))
            except Exception:  # noqa: BLE001
                continue
            verdict = str(item.get("verdict") or "").strip().lower()
            if verdict not in {"fix", "valid", "unsure"}:
                continue
            reviews[idx] = {"verdict": verdict, "reason": str(item.get("reason") or "")[:240]}

    counts = {"reviewed": 0, "fix": 0, "valid": 0, "unsure": 0, "errors": len(errors)}
    by_id = {c["id"]: c for c in candidates}
    for idx, result in reviews.items():
        c = by_id.get(idx)
        if not c:
            continue
        entry = None
        # wrong 可能有多个条目（理论上不应该），按 wrong+right 精确找回。
        for item in entries:
            if str(item.get("wrong") or "") == c["wrong"] and str(item.get("right") or "") == c["right"]:
                entry = item
                break
        if entry is None:
            continue
        verdict = result["verdict"]
        if glossary.never_trusted(c["wrong"], c["right"]):
            verdict = "valid"
            result["reason"] = "硬规则：两边都是合法术语/翻译/名称变体，不自动采信。"
            result["verdict"] = "valid"
        entry["status"] = {"fix": "trusted", "valid": "blocked", "unsure": "candidate"}[verdict]
        entry["ai_reviewed"] = True
        entry["review_verdict"] = verdict
        entry["review_note"] = result["reason"]
        entry["reviewed_at"] = __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds")
        counts["reviewed"] += 1
        counts[verdict] += 1
    if counts["reviewed"]:
        doc = glossary.load(data_dir)
        by_key = {
            (str(e.get("wrong") or "").lower(), str(e.get("right") or "").lower()): e
            for e in doc.get("entries", [])
        }
        for idx, result in reviews.items():
            c = by_id.get(idx)
            if not c:
                continue
            target = by_key.get((c["wrong"].lower(), c["right"].lower()))
            if target is not None:
                target.update(
                    status={"fix": "trusted", "valid": "blocked", "unsure": "candidate"}[result["verdict"]],
                    ai_reviewed=True,
                    review_verdict=result["verdict"],
                    review_note=result["reason"],
                    reviewed_at=__import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
                )
        glossary.save(data_dir, doc)
    return counts


def review_candidates(
    data_dir: str | Path | None,
    llm,
    session_id: str | None = None,
    include_trusted: bool = False,
) -> dict:
    """自动审核候选词条。session_id 给定时只审该场发现的词条；否则审全部 AI 词条。"""
    doc = glossary.load(data_dir)
    wanted = []
    for entry in doc.get("entries", []):
        if entry.get("source") == "user":
            continue
        status = str(entry.get("status") or "candidate")
        if status == "blocked":
            continue
        if status == "trusted" and not include_trusted:
            continue
        if session_id and session_id not in (entry.get("sessions") or []):
            continue
        wanted.append(entry)
    return review_entries(data_dir, llm, wanted)
