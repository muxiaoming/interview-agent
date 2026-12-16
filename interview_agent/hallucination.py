"""Whisper 幻觉的通用审计：低置信度/无声片段交给 LLM 结合上下文判断。

固定短语过滤只是兜底；这里优先使用 ASR 自带置信度和音频前级的 VAD 结果，
只让模型判断“这段是否根本不像面试里会说的话”，不改写真实文本。
"""
from __future__ import annotations

import json


def suspicion_reasons(seg: dict) -> list[str]:
    """列出触发审计的 ASR 置信度信号；没有元数据时返回空列表。"""
    reasons: list[str] = []
    no_speech = _num(seg.get("no_speech_prob"))
    logprob = _num(seg.get("avg_logprob"))
    compression = _num(seg.get("compression_ratio"))
    temperature = _num(seg.get("temperature"))
    if no_speech is not None and no_speech >= 0.6:
        reasons.append("no_speech_prob>=0.6")
    if logprob is not None and logprob <= -1.0:
        reasons.append("avg_logprob<=-1.0")
    if compression is not None and compression >= 2.4:
        reasons.append("compression_ratio>=2.4")
    if temperature is not None and temperature >= 0.8:
        reasons.append("temperature>=0.8")
    return reasons


def suspicious_indices(segments: list[dict]) -> list[int]:
    return [i for i, seg in enumerate(segments) if suspicion_reasons(seg)]


def audit_segments(segments: list[dict], llm, batch_size: int = 12) -> tuple[list[dict], list[dict], dict]:
    """只审计可疑段；无法确认时保留，所有删除都写入审计记录。"""
    suspicious = suspicious_indices(segments)
    stats = {"audited": len(suspicious), "dropped": 0, "batches": 0}
    if not suspicious:
        return [dict(s) for s in segments], [], stats

    system = (
        "你是面试转写质检员。输入是 Whisper 的 ASR 片段，其中 candidates 是低置信度、"
        "可能是静音/噪声处生成的候选；other_context 是真实相邻文本。请判断每个候选"
        "是否是模型凭空生成的幻觉（例如与面试无关的固定宣传语、整段没有真实语音却出现"
        "的文字、和上下文完全无关的句子）。真实的问答、自我介绍、技术术语、口头禅、"
        "重复说话、短应答都不是幻觉，必须保留。改词、纠错不是你的任务。"
        "不确定时 keep=true。返回严格 JSON："
        '{"decisions":[{"id":0,"keep":true,"reason":"简短理由"}]}。'
    )
    dropped: list[dict] = []
    kept = [dict(s) for s in segments]
    drop_ids: set[int] = set()

    for start in range(0, len(suspicious), batch_size):
        batch = suspicious[start : start + batch_size]
        candidates = []
        for local_id, idx in enumerate(batch):
            seg = segments[idx]
            candidates.append(
                {
                    "id": local_id,
                    "segment": idx,
                    "start": seg.get("start"),
                    "end": seg.get("end"),
                    "speaker": seg.get("speaker"),
                    "track": seg.get("track"),
                    "text": seg.get("text"),
                    "reasons": suspicion_reasons(seg),
                    "confidence": {
                        key: seg.get(key)
                        for key in ("no_speech_prob", "avg_logprob", "compression_ratio", "temperature")
                        if seg.get(key) is not None
                    },
                    "before": [segments[j].get("text", "") for j in range(max(0, idx - 2), idx)],
                    "after": [segments[j].get("text", "") for j in range(idx + 1, min(len(segments), idx + 3))],
                }
            )
        user = (
            "只判断 candidates，不要修改或重写文本。没有足够证据时 keep=true。\n\n"
            + json.dumps({"candidates": candidates}, ensure_ascii=False)
        )
        data = llm.chat_json(system, user)
        stats["batches"] += 1
        decisions = data.get("decisions") or data.get("items") or []
        by_id: dict[int, dict] = {}
        for item in decisions:
            try:
                by_id[int(item.get("id"))] = item
            except (TypeError, ValueError):
                continue
        for local_id, idx in enumerate(batch):
            decision = by_id.get(local_id)
            if not decision:
                continue
            keep = decision.get("keep")
            if keep is False or decision.get("drop") is True:
                seg = segments[idx]
                drop_ids.add(idx)
                dropped.append(
                    {
                        "index": idx,
                        "start": seg.get("start"),
                        "end": seg.get("end"),
                        "speaker": seg.get("speaker"),
                        "track": seg.get("track"),
                        "text": seg.get("text"),
                        "source": "llm_audit",
                        "reasons": suspicion_reasons(seg),
                        "reason": str(decision.get("reason", ""))[:300],
                    }
                )

    kept = [seg for i, seg in enumerate(kept) if i not in drop_ids]
    stats["dropped"] = len(dropped)
    return kept, dropped, stats


def _num(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
