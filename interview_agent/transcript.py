"""转写文本的读取、说话人归一化、口癖归一化、Markdown 渲染。"""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from . import config
from .textutil import count_units, fmt_ts, normalize_text
from .termfix import apply_terms

SPEAKER_LABELS = {"interviewer": "面试官", "candidate": "我", "unknown": "未知"}

ALIASES = {
    "interviewer": {"interviewer", "面试官", "面试官1", "面试官2", "面试官a", "面试官b", "面试人", "hr", "提问者"},
    "candidate": {"candidate", "me", "self", "我", "候选人", "面试者", "应聘者", "答", "回答者"},
}

QUESTION_HINT = re.compile(
    r"(吗|呢|吧|什么|怎么|为什么|如何|哪|多少|介绍|说说|讲讲|有没有|能不能|可不可以|是否|谈一谈|聊一聊)"
)

# Whisper 在静音/噪声上反复生成的“训练字幕”幻觉。只匹配完整特征短语，
# 不做单独的“点赞/订阅”替换，避免误删面试中真实讨论的“文档有多少人点赞”。
HALLUCINATION_PATTERNS = (
    re.compile(r"请不吝点赞[\s\S]{0,100}?栏目", re.I),
    re.compile(r"请不吝点赞[\s\S]{0,60}?打赏", re.I),
    re.compile(r"明镜与点点栏目", re.I),
    re.compile(r"字幕由\s*Amara\s*社区提供", re.I),
    re.compile(r"字幕(?:志愿者|由)[^\n]{0,20}(?:提供|制作)", re.I),
    re.compile(r"(?:谢谢|感谢)观看", re.I),
)


def remove_hallucinations(segments: list[dict]) -> tuple[list[dict], list[dict]]:
    """去掉已知的 Whisper 字幕幻觉，返回 (清理后片段, 被清理记录)。

    幻觉有时单独成段，有时接在真实句子后面；这里只删特征短语，保留同段
    剩余的真实文字。被删内容写入 filtered 记录，便于追溯。
    """
    out: list[dict] = []
    removed: list[dict] = []
    for i, seg in enumerate(segments):
        original = str(seg.get("text", ""))
        cleaned = original
        for pattern in HALLUCINATION_PATTERNS:
            cleaned = pattern.sub("", cleaned)
        if cleaned == original:
            out.append(dict(seg))
            continue
        removed.append(
            {
                "index": i,
                "start": seg.get("start"),
                "end": seg.get("end"),
                "speaker": seg.get("speaker"),
                "track": seg.get("track"),
                "text": original,
            }
        )
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        cleaned = re.sub(r"\s+([，,。.!！?？;；])", r"\1", cleaned)
        cleaned = cleaned.strip(" \t\r\n,，;；")
        if cleaned:
            out.append({**seg, "text": cleaned})
    return out, removed


def normalize_speaker(value: str | None) -> str:
    if not value:
        return "unknown"
    v = str(value).strip().lower()
    for canonical, names in ALIASES.items():
        if v in names:
            return canonical
    if "面试官" in v or "interview" in v:
        return "interviewer"
    if v in {"我", "候选", "candidat"} or "候选" in v:
        return "candidate"
    return "unknown"


def _seg_start(seg: dict) -> float:
    for k in ("start", "start_time", "begin", "from"):
        if k in seg and seg[k] is not None:
            return float(seg[k])
    return 0.0


def _seg_end(seg: dict, start: float, text: str) -> float:
    for k in ("end", "end_time", "stop", "to"):
        if k in seg and seg[k] is not None:
            return float(seg[k])
    return start + max(1.0, count_units(text) / 4.2)


def _seg_text(seg: dict) -> str:
    for k in ("text", "content", "sentence", "utterance"):
        if k in seg and seg[k]:
            return str(seg[k]).strip()
    return ""


def infer_unknown_speakers(segments: list[dict]) -> list[dict]:
    """启发式给未知说话人打标签。

    有明确说话人时不动；没有时按“疑问句=面试官、其余按上一句交替”推断。
    这只用于单轨手机录音，双轨录音请直接用 speaker/system/mic。
    """
    last = None
    for i, seg in enumerate(segments):
        if seg["speaker"] != "unknown":
            last = seg["speaker"]
            continue
        t = seg["text"]
        is_question = bool(re.search(r"[？?]\s*$", t)) or (
            count_units(t) <= 50 and bool(QUESTION_HINT.search(t)) and not re.search(r"[。.]\s*$", t)
        )
        if is_question:
            seg["speaker"] = "interviewer"
        elif last == "interviewer":
            seg["speaker"] = "candidate"
        elif last == "candidate":
            seg["speaker"] = "interviewer"
        else:
            seg["speaker"] = "candidate"
        last = seg["speaker"]
    return segments


def _parse_text(text: str) -> dict:
    """解析 '[00:12] 面试官：...' 或 '面试官: ...' 形式的纯文本。"""
    segments: list[dict] = []
    current_start = 0.0
    line_re = re.compile(
        r"^\s*(?:\[?(\d{1,2}):(\d{2})(?::(\d{2}))?\]?\s*)?"
        r"(面试官|候选人|面试者|我|interviewer|candidate)\s*[:：]\s*(.*)$",
        re.I,
    )
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = line_re.match(line)
        if not m:
            if segments:
                segments[-1]["text"] += " " + line
            continue
        h, mnt, sec, who, body = m.groups()
        if h is not None:
            start = int(h) * 3600 + int(mnt) * 60 + int(sec or 0)
        else:
            start = current_start
        who_n = normalize_speaker(who)
        seg = {"start": float(start), "end": 0.0, "speaker": who_n, "text": body.strip()}
        seg["end"] = _seg_end(seg, start, seg["text"])
        segments.append(seg)
        current_start = seg["end"]
    return {"language": "zh", "segments": segments}


def load_transcript(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    suffix = p.suffix.lower()
    if suffix == ".json":
        raw = json.loads(p.read_text(encoding="utf-8-sig"))
    else:
        raw = _parse_text(p.read_text(encoding="utf-8-sig"))

    if isinstance(raw, list):
        raw = {"segments": raw}
    segs = raw.get("segments") or raw.get("turns") or raw.get("data") or []
    if not isinstance(segs, list):
        raise ValueError("转写文件里没有 segments/turns 数组")

    cleaned: list[dict] = []
    for seg in segs:
        if not isinstance(seg, dict):
            continue
        text = _seg_text(seg)
        if not text:
            continue
        start = _seg_start(seg)
        end = _seg_end(seg, start, text)
        if end <= start:
            end = start + max(1.0, count_units(text) / 4.2)
        cleaned.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "speaker": normalize_speaker(seg.get("speaker") or seg.get("role")),
                "text": text,
            }
        )
    cleaned.sort(key=lambda s: (s["start"], s["end"]))
    cleaned = infer_unknown_speakers(cleaned)

    duration = raw.get("duration_sec") or raw.get("duration") or (cleaned[-1]["end"] if cleaned else 0)
    return {
        "language": raw.get("language", "zh"),
        "duration_sec": float(duration),
        "segments": cleaned,
        "source": raw.get("source", p.name),
    }


def _compact_text(text: str) -> str:
    return re.sub(r"[\s，。！？、；：,.!?;:\"'“”‘’（）()【】\[\]…—-]", "", str(text)).lower()


def dedupe_mic_echoes(
    system_segments: list[dict],
    mic_segments: list[dict],
    offset_mic: float = 0.0,
    overlap_sec: float = 0.8,
    ratio_threshold: float = 0.78,
) -> tuple[list[dict], list[dict]]:
    """删掉 mic 里串进来的面试官原话。

    mic 是开放麦克风，会同步收到面试官声音；system 轨已经有同一句话时，
    只保留 system 版本，避免同一问题被算成“我”的回答。
    """
    system = [
        {
            "start": float(s["start"]),
            "end": float(s["end"]),
            "text": _compact_text(s.get("text", "")),
        }
        for s in system_segments
    ]
    kept: list[dict] = []
    removed: list[dict] = []
    for raw in mic_segments:
        m = {**raw, "start": float(raw["start"]) + offset_mic, "end": float(raw["end"]) + offset_mic}
        text = _compact_text(m.get("text", ""))
        duplicate = False
        if len(text) >= 4:
            overlapping: list[dict] = []
            for s in system:
                if len(s["text"]) < 4:
                    continue
                overlap = min(m["end"], s["end"]) - max(m["start"], s["start"])
                if overlap < overlap_sec:
                    continue
                overlapping.append(s)
                if text in s["text"] or s["text"] in text:
                    duplicate = True
                    break
                ratio = SequenceMatcher(None, text, s["text"]).ratio()
                # 开头常出现：麦克风先收到面试官外放，system 回环稍晚才写入；
                # 这种“提前结束、紧贴 system 起点”的短问句可以放宽一点阈值。
                required = ratio_threshold
                if m["start"] < s["start"] and m["end"] <= s["end"] + 1.0 and len(text) <= 10:
                    required = min(required, 0.65)
                if ratio >= required:
                    duplicate = True
                    break
            if not duplicate and overlapping:
                combined = "".join(s["text"] for s in sorted(overlapping, key=lambda x: x["start"]))
                if text in combined or combined in text:
                    duplicate = True
                elif SequenceMatcher(None, text, combined).ratio() >= ratio_threshold:
                    duplicate = True
        if duplicate:
            removed.append(raw)
        else:
            kept.append(raw)
    return kept, removed


def merge_tracks(
    system_segments: list[dict],
    mic_segments: list[dict],
    offset_mic: float = 0.0,
    dedupe: bool = True,
    stats: dict | None = None,
) -> list[dict]:
    """双轨合并：system=面试官，mic=我；默认删掉 mic 里的面试官串音。"""
    if dedupe:
        mic_segments, removed = dedupe_mic_echoes(system_segments, mic_segments, offset_mic)
        if stats is not None:
            stats["mic_echoes_removed"] = len(removed)
    merged: list[dict] = []
    for s in system_segments:
        merged.append({**s, "speaker": "interviewer", "track": "system"})
    for s in mic_segments:
        merged.append({**s, "speaker": "candidate", "track": "mic", "start": s["start"] + offset_mic, "end": s["end"] + offset_mic})
    merged.sort(key=lambda s: (s["start"], s["end"]))
    return merged


def total_duration(segments: list[dict]) -> float:
    if not segments:
        return 0.0
    return max(s["end"] for s in segments)


def normalize_segments(segments: list[dict]) -> tuple[list[dict], dict]:
    out: list[dict] = []
    totals = {
        "filler_chars_removed": 0,
        "repeated_phrases_collapsed": 0,
        "stutter_collapsed": 0,
        "discourse_fillers_removed": 0,
        "term_replacements": 0,
        "units_before": 0,
        "units_after": 0,
    }
    for seg in segments:
        clean, stats = normalize_text(seg["text"])
        clean, term_stats = apply_terms(clean)
        stats["term_replacements"] = term_stats["term_replacements"]
        if not clean:
            clean = seg["text"]
        out.append({**seg, "text": clean})
        for k in totals:
            totals[k] += int(stats.get(k, 0))
    totals["units_before"] = sum(count_units(s["text"]) for s in segments)
    totals["units_after"] = sum(count_units(s["text"]) for s in out)
    return out, totals


def normalize_segments_llm(segments: list[dict], llm) -> tuple[list[dict], dict]:
    """AI 校正：修正明显 ASR 错误并清理口误，不改事实。

    分段送模型，输出按 id 对齐；长度异常或缺失的段落保留规则版结果。
    """
    import json

    stats = {"llm_changed": 0, "llm_batches": 0, "units_before": count_units("".join(s["text"] for s in segments))}
    terms = config.glossary_terms()
    glossary = ""
    if terms:
        glossary = " 领域词表（只作参考，不要为了套词而改写）：" + "、".join(terms) + "。"
    system = (
        "你是面试转写校对员。请根据上下文校正语音识别中的明显错误（同音字、技术术语、专有名词），"
        "再删除语气词、无意义重复、口误和半句重来，补全必要的标点。"
        "严禁总结、扩写、补充候选人没说过的事实或观点；不确定的地方保留原文。"
        "ReAct 和 Plan 是 Agent 的模式名，不要改成 React/Vue 等框架名。"
        + glossary
        + " 返回严格 JSON。"
    )
    out = [dict(s) for s in segments]
    chunk_size = 60
    for start in range(0, len(segments), chunk_size):
        chunk = segments[start : start + chunk_size]
        payload = [{"id": i, "text": s["text"]} for i, s in enumerate(chunk)]
        user = (
            '输入是带 id 的转写片段。返回 {"segments":[{"id":0,"text":"归一化后的文本"}]}，'
            "id 必须与输入一一对应，不要合并或拆分片段。\n\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        data = llm.chat_json(system, user)
        items = data.get("segments") or data.get("items") or []
        got = {}
        for item in items:
            try:
                got[int(item.get("id"))] = str(item.get("text", "")).strip()
            except Exception:
                continue
        for local_id, seg in enumerate(chunk):
            new = got.get(local_id)
            if not new:
                continue
            old_len = max(1, len(seg["text"]))
            if len(new) < old_len * 0.3 or len(new) > old_len * 1.5 + 30:
                continue
            if new != seg["text"]:
                stats["llm_changed"] += 1
                out[start + local_id]["text"] = new
        stats["llm_batches"] += 1
    stats["units_after"] = count_units("".join(s["text"] for s in out))
    return out, stats


def correct_segments_llm(
    segments: list[dict],
    llm,
    extra_terms: list[str] | None = None,
    audit: bool = False,
    context: str = "",
    blocked: list[str] | None = None,
    cache: dict | None = None,
) -> tuple[list[dict], dict]:
    """根据语义校正 ASR 错误，不删除、不合并、不生成报告。

    返回校正后的分段和一个 ``terms`` 列表，调用方可把新发现的
    “误写 -> 正确写法”写入词库。``audit=True`` 用于第二遍复核：只找
    第一遍之后仍残留的同音字、错词和上下文不通，做最小修正。
    """
    import json

    import hashlib

    stats = {
        "llm_changed": 0,
        "llm_batches": 0,
        "cache_hits": 0,
        "units_before": count_units("".join(s["text"] for s in segments)),
    }
    defaults = [
        "PgSQL", "PostgreSQL", "Elasticsearch", "NestJS", "Redis", "MinerU",
        "RAG", "父块", "子块", "向量检索", "关键词检索", "混合检索", "重排", "召回",
        "Agent", "ReAct", "Plan", "Tool Call", "LLM-as-a-Judge", "MRR", "Recall",
    ]
    terms = list(dict.fromkeys([*defaults, *config.glossary_terms(), *(extra_terms or [])]))
    if audit:
        role = (
            "你是面试转写复核员。下面是一份已经做过一遍校正的转写稿。请通读上下文，"
            "找出仍然存在的语音识别错误：同音字/近音词、技术术语和产品名写错、"
            "因识别错误导致的语义不通或上下文明显不合。只做有把握的最小修正；"
            "没有错误就原样返回。不要改说话风格、不要删句、合并、拆分、总结、扩写或补事实；"
            "不确定的词保留原文。"
        )
    else:
        role = (
            "你是面试转写校对员。请根据上下文校正语音识别错误，不只是查固定词表："
            "同音字/近音词、技术术语、产品名、专有名词、错词、乱码，以及因 ASR 错误"
            "造成的不通顺的句子都要判断。也要修正不明显的误识别，例如 lag->RAG、"
            "项链->向量、Engine->Agent（仅上下文是 Agent 时）、NASA GS->NestJS。"
            "必须保持原意、信息量、事实和说话人不变：不要删除、合并、拆分、总结、"
            "扩写或改写表达风格；不确定的词保留原文。"
        )
    system = (
        role
        + " 常见正确写法：PgSQL、Elasticsearch、NestJS、MinerU、RAG、父块、子块、"
        "向量检索、混合检索、重排、召回、Agent、ReAct、Plan、Tool Call。"
        "领域词表（只作参考，不要为了套词而硬改）：" + "、".join(terms) + "。"
        "返回严格 JSON。"
    )
    if context:
        system += "\n" + context
    if blocked:
        system += (
            "\n以下词不要仅凭词形硬改；只有在上下文明确是错字/同音错误时才改："
            + "、".join(blocked[:40])
            + "。"
        )
    out = [dict(s) for s in segments]
    chunk_size = 60
    suggestions: list[dict] = []
    seen_terms: set[tuple[str, str]] = set()
    for start in range(0, len(segments), chunk_size):
        chunk = segments[start : start + chunk_size]
        payload = [{"id": i, "text": s["text"]} for i, s in enumerate(chunk)]
        user = (
            '输入是带 id 的转写片段。返回 '
            '{"segments":[{"id":0,"text":"校正后的文本"}],'
            '"terms":[{"wrong":"误写","right":"正确写法"}]}。'
            "id 必须与输入一一对应，不要合并或拆分片段；无法确定时原样返回。"
            "terms 只列真正的 ASR 误识别（同音/近音/漏字）的短词和最小改正，最多 10 条；"
            "不要列正确术语的同义/同义翻译、缩写扩展、大小写变体或另一个合法术语"
            "（如 JS→TS、RRF/倒数排名融合、Context Precision/上下文精度都不算误写）；没有就返回空数组。\n\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        key_material = f"{getattr(llm, 'model', '')}\n{system}\n{user}"
        key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
        cache_hit = bool(cache is not None and key in cache)
        if cache_hit:
            data = cache[key]
            stats["cache_hits"] += 1
        else:
            data = llm.chat_json(system, user)
            stats["llm_batches"] += 1
            if cache is not None:
                cache[key] = data
        items = data.get("segments") or data.get("items") or []
        got: dict[int, str] = {}
        for item in items:
            try:
                got[int(item.get("id"))] = str(item.get("text", "")).strip()
            except Exception:  # noqa: BLE001
                continue
        for local_id, seg in enumerate(chunk):
            new = got.get(local_id)
            if not new:
                continue
            old = str(seg["text"])
            # 只接受长度接近、没有明显删句/扩写的校正。
            if len(new) < max(1, int(len(old) * 0.55)) or len(new) > len(old) * 1.35 + 20:
                continue
            if new != old:
                stats["llm_changed"] += 1
                out[start + local_id]["text"] = new
        if cache_hit:
            continue
        for item in data.get("terms") or []:
            if not isinstance(item, dict):
                continue
            wrong = str(item.get("wrong") or item.get("from") or "").strip()
            right = str(item.get("right") or item.get("to") or "").strip()
            key = (wrong.lower(), right.lower())
            if key in seen_terms or not wrong or not right or key[0] == key[1]:
                continue
            seen_terms.add(key)
            suggestions.append({"wrong": wrong, "right": right})
    stats["units_after"] = count_units("".join(s["text"] for s in out))
    stats["term_suggestions"] = suggestions
    stats["llm_audit"] = bool(audit)
    return out, stats


def segments_markdown(segments: list[dict], with_ts: bool = True) -> str:
    lines = []
    for seg in segments:
        who = SPEAKER_LABELS.get(seg["speaker"], seg["speaker"])
        ts = f"[{fmt_ts(seg['start'])}] " if with_ts else ""
        lines.append(f"{ts}**{who}**：{seg['text']}")
    return "\n\n".join(lines)


def save_json(path: str | Path, payload) -> None:
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
