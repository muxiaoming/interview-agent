"""纯文本工具：计量、口癖清洗、时间格式化、模糊匹配。"""
from __future__ import annotations

import json
import re

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")

FILLER_CHARS = "嗯啊呃额哦唔"
DISCOURSE_WORDS = ["那个", "这个", "就是", "然后", "其实", "反正", "怎么说呢", "就是说", "你知道吧", "对吧", "是吧"]


def count_units(text: str) -> int:
    """中文按字、英文按词计数，作为“语速单位”。"""
    return len(CJK_RE.findall(text)) + len(WORD_RE.findall(text))


def count_filler_chars(text: str) -> int:
    return len(re.findall(f"[{FILLER_CHARS}]", text))


def count_filler_words(text: str) -> int:
    total = 0
    for w in DISCOURSE_WORDS:
        total += len(re.findall(re.escape(w), text))
    return total


def filler_rate_per_100(text: str) -> float:
    units = max(1, count_units(text))
    return (count_filler_chars(text) + count_filler_words(text)) / units * 100


def normalize_text(text: str) -> tuple[str, dict]:
    """规则版归一化：去口癖、合并重复短语、合并结巴、清理标点。

    只处理“表达层”，不改事实。事实性错误留给分析报告标注。
    """
    stats = {
        "units_before": count_units(text),
        "filler_chars_removed": count_filler_chars(text),
        "repeated_phrases_collapsed": 0,
        "stutter_collapsed": 0,
        "discourse_fillers_removed": 0,
        "units_after": 0,
    }
    discourse_before = len(re.findall(r"那个|这个|就是", text))
    cleaned = re.sub(f"[{FILLER_CHARS}]+", "", text)

    # “那个那个”“就是就是”“然后然后”这类纯重复
    for w in ["那个", "这个", "就是", "然后", "其实", "反正", "怎么说呢"]:
        cleaned, n = re.subn(rf"(?:{re.escape(w)})(?:[，,、\s]*{re.escape(w)})+", w, cleaned)
        stats["repeated_phrases_collapsed"] += n

    # 孤立的“那个/这个/就是”（前后都是标点或空白）
    cleaned = re.sub(r"(?<=[，。！？；：\s])(?:那个|这个|就是)(?=[，。！？；：\s])", "", cleaned)
    # 句首的“那个/这个/就是 + 逗号”
    cleaned = re.sub(r"^(?:那个|这个|就是)[，,]\s*", "", cleaned)
    # 句首的“就是/那个/这个 + 常见口语后接词”
    cleaned = re.sub(r"^(?:就是|那个|这个)(?=[我你他她它这那一直就做说讲主每当先后也还又已])", "", cleaned)
    # 逗号后的“就是 + 主语/指示词/副词”
    cleaned = re.sub(r"(?<=[，。！？；：\s])就是(?=[我你他她它这那主每当先后也还又已])", "", cleaned)
    # 逗号后的“那个 + 高频口语后接词”
    cleaned = re.sub(
        r"(?<=[，。！？；：\s])那个(?=(?:一直|就|在|做|说|讲|我们|我|你|他|她|它|其实|然后|所以|因为|但是|不过|可能|应该|要|会|能|每|当|先|后|也|还|又|已))",
        "",
        cleaned,
    )

    # 孤立的“就是说”作为口头禅时删掉（保留“也就是说”等有实义的表达）
    cleaned = re.sub(r"(?<=[，。！？；：\s])就是说(?=[，。！？；：\s])", "", cleaned)

    # 三个以上相同字连打，按结巴处理（两个重复可能是正常叠词）
    cleaned, n = re.subn(r"([\u4e00-\u9fff])\1{2,}", r"\1", cleaned)
    stats["stutter_collapsed"] += n

    # 标点清理
    cleaned = re.sub(r"[，,]{2,}", "，", cleaned)
    cleaned = re.sub(r"([。！？；：])\1+", r"\1", cleaned)
    cleaned = re.sub(r"([。！？；：])\s*[，,]+", r"\1", cleaned)
    cleaned = re.sub(r"[，,]\s*([。！？；：])", r"\1", cleaned)
    cleaned = re.sub(r"^\s*[，,。；：、\s]+", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()

    stats["discourse_fillers_removed"] = max(0, discourse_before - len(re.findall(r"那个|这个|就是", cleaned)))
    stats["units_after"] = count_units(cleaned)
    return cleaned, stats


def pretty_text(text: str) -> str:
    """只修饰显示：去掉中文之间的多余空格，保留英文单词间空格。"""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    s = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", s)
    s = re.sub(r"\s+([，。！？；：、）】》])", r"\1", s)
    s = re.sub(r"([（【《])\s+", r"\1", s)
    return s


def fmt_ts(seconds: float) -> str:
    s = int(max(0, seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


def fmt_duration(seconds: float) -> str:
    s = int(max(0, seconds))
    if s < 60:
        return f"{s} 秒"
    return f"{s // 60} 分 {s % 60} 秒"


def pct(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}%"


def slugify(value: str, maxlen: int = 24) -> str:
    value = re.sub(r'[\\/:*?"<>|\s]+', "-", value.strip())
    value = re.sub(r"-{2,}", "-", value).strip("-")
    return value[:maxlen] or "session"


def extract_json(text: str):
    """从 LLM 输出里尽量抠出 JSON。"""
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return None
    return None


def bigrams(text: str) -> set[str]:
    s = re.sub(r"[\s\W_]+", "", text.lower())
    return {s[i : i + 2] for i in range(max(0, len(s) - 1))}


def coverage(question: str, answer: str) -> float:
    """问题关键词被回答覆盖的比例，用于粗判是否偏题。"""
    qb = bigrams(question)
    if not qb:
        return 0.0
    ab = bigrams(answer)
    return len(qb & ab) / len(qb)


def jaccard(a: str, b: str) -> float:
    ba, bb = bigrams(a), bigrams(b)
    if not ba or not bb:
        return 0.0
    return len(ba & bb) / len(ba | bb)


def question_key(text: str) -> str:
    t = re.sub(r"[，。！？；：、,.!?;:\s]+", "", text)
    for w in ["请问", "能不能", "可以", "你", "一下", "大概", "简单", "说说", "讲讲", "介绍"]:
        t = t.replace(w, "")
    return t
