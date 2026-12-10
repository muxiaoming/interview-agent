"""表达指标与规则评分。

设计原则：
- 所有分数都可解释，报告里给出原始指标和触发信号；
- 流利度、紧张度只是“行为信号”，不是心理诊断；
- 没有 LLM 也能产出可用结果，LLM 只做语义增强。
"""
from __future__ import annotations

import math
import re
import statistics
from pathlib import Path

from .textutil import (
    count_filler_chars,
    count_filler_words,
    count_units,
    coverage,
)

SELF_CORRECTION = re.compile(r"不对|不是|说错|重来|应该是|更正|我指的是|口误")
HEDGE = re.compile(r"可能|应该|大概|好像|也许|不太确定|不确定|感觉|估计")
UNKNOWN = re.compile(r"不知道|没做过|没了解|不太清楚|没接触过|忘了|不会")
STRUCT = re.compile(r"首先|其次|最后|第一|第二|第三|一方面|另一方面|背景|目标|行动|结果|因为|所以|但是|不过|总结")
NUMBER = re.compile(r"\d+(?:\.\d+)?%?|[一二三四五六七八九十百千万亿]+(?:个|次|万|亿|年|月|天|人|条|倍|毫秒|秒)")
STAR = re.compile(r"当时|背景|目标|负责|做法|行动|结果|最后|复盘|学到|冲突|沟通")
REPEAT = re.compile(r"([\u4e00-\u9fff]{2,3})\1")
STUTTER = re.compile(r"([\u4e00-\u9fff])\1{2,}")


def _gaps(segments: list[dict]) -> list[float]:
    out = []
    for prev, nxt in zip(segments, segments[1:]):
        gap = nxt["start"] - prev["end"]
        if gap > 0.4:
            out.append(round(gap, 2))
    return out


def _fluency_subscores(m: dict) -> dict:
    rate = m["rate"]
    rate_score = 0.0 if rate <= 0 else max(0.0, 100 - abs(rate - 240) / 240 * 100)
    filler_score = max(0.0, 100 - m["filler_rate"] * 8)
    pause_score = max(0.0, 100 - m["pause_ratio"] * 250)
    rep_score = max(0.0, 100 - (m["repetition"] + m["self_correction"]) * 12)
    latency_score = max(0.0, 100 - max(0.0, m["latency"] - 1) * 20)
    total = (
        rate_score * 0.25
        + filler_score * 0.25
        + pause_score * 0.20
        + rep_score * 0.15
        + latency_score * 0.15
    )
    return {
        "rate_score": round(rate_score, 1),
        "filler_score": round(filler_score, 1),
        "pause_score": round(pause_score, 1),
        "repetition_score": round(rep_score, 1),
        "latency_score": round(latency_score, 1),
        "total": round(total, 1),
    }


def _quality(question: str, answer: str, m: dict, qtype: str) -> tuple[float | None, list[str], list[str]]:
    if qtype == "寒暄":
        return None, [], []
    score = 3.0
    issues: list[str] = []
    strengths: list[str] = []
    units = m["units"]

    if qtype == "反问":
        if units >= 15:
            score = 4.0
            strengths.append("有准备反问，能体现对岗位的兴趣")
        else:
            score = 2.5
            issues.append("反问过短或没有反问")
        return round(min(5.0, max(1.0, score)) * 2) / 2, issues, strengths

    if units < 25:
        score -= 0.8
        issues.append("回答过短，信息量不足")
    elif units < 60:
        score -= 0.2
        issues.append("展开不够，缺少细节")
    if m["duration"] > 300:
        score -= 0.3
        issues.append("单题过长，重点容易散")

    if qtype in {"项目", "行为面", "自我介绍"}:
        if m["numbers"] >= 2:
            score += 0.3
            strengths.append("有量化结果")
        else:
            issues.append("缺少量化结果或具体数据")
    elif m["numbers"] >= 1:
        strengths.append("回答里有具体数字")

    if m["structure"] >= 2:
        score += 0.3
        strengths.append("有结构词，表达有条理")
    elif units >= 80:
        issues.append("结构感偏弱，建议先结论再展开")

    if qtype == "行为面" and m["star"] >= 2:
        score += 0.3
        strengths.append("有 STAR 要素")
    if qtype == "自我介绍" and 120 <= units <= 400:
        score += 0.2
        strengths.append("自我介绍长度合适")

    if m["filler_rate"] > 5:
        score -= 0.5
        issues.append("口癖偏多，影响专业感")
    if m["unknown"] > 0:
        score -= 0.6
        issues.append("出现“不知道/没做过”，缺少边界与迁移思路")
    if m["latency"] > 3:
        score -= 0.3
        issues.append("听完问题后停顿偏久")
    if m["hedge_rate"] > 2:
        score -= 0.2
        issues.append("模糊限定词偏多，结论不够笃定")

    return round(min(5.0, max(1.0, score)) * 2) / 2, issues, strengths


def answer_metrics(question_segments: list[dict], answer_segments: list[dict], qtype: str) -> dict:
    q_text = "".join(s["text"] for s in question_segments)
    a_text = "".join(s["text"] for s in answer_segments)
    q_end = question_segments[-1]["end"] if question_segments else answer_segments[0]["start"]
    a_start = answer_segments[0]["start"]
    a_end = answer_segments[-1]["end"]
    duration = max(0.0, a_end - a_start)
    gaps = _gaps(answer_segments)
    pause_total = sum(gaps)
    long_pauses = [g for g in gaps if g >= 1.5]
    units = count_units(a_text)
    speaking = max(0.1, duration - pause_total)
    rate = units / speaking * 60 if speaking > 0 else 0.0
    filler_events = count_filler_chars(a_text) + count_filler_words(a_text)
    filler_rate = filler_events / max(1, units) * 100
    repetition = len(REPEAT.findall(a_text)) + len(STUTTER.findall(a_text))
    self_correction = len(SELF_CORRECTION.findall(a_text))
    hedge = len(HEDGE.findall(a_text))
    unknown = len(UNKNOWN.findall(a_text))
    numbers = len(NUMBER.findall(a_text))
    structure = len(STRUCT.findall(a_text))
    star = len(STAR.findall(a_text))
    latency = max(0.0, a_start - q_end)

    m = {
        "duration": round(duration, 1),
        "speaking_sec": round(speaking, 1),
        "pause_total": round(pause_total, 1),
        "pause_count": len(gaps),
        "long_pause_count": len(long_pauses),
        "max_pause": round(max(gaps), 2) if gaps else 0.0,
        "pause_ratio": round(pause_total / duration * 100, 1) if duration > 0 else 0.0,
        "units": units,
        "rate": round(rate, 1),
        "filler_events": filler_events,
        "filler_rate": round(filler_rate, 2),
        "repetition": repetition,
        "self_correction": self_correction,
        "hedge_rate": round(hedge / max(1, units) * 100, 2),
        "unknown": unknown,
        "numbers": numbers,
        "structure": structure,
        "star": star,
        "latency": round(latency, 2),
        "coverage": round(coverage(q_text, a_text), 3),
    }
    m["fluency"] = _fluency_subscores(m)
    quality, issues, strengths = _quality(q_text, a_text, m, qtype)
    m["quality"] = quality
    m["issues"] = issues
    m["strengths"] = strengths
    return m


def nervous_signals(metrics: dict, acoustic: dict | None = None) -> list[dict]:
    signals: list[dict] = []

    def add(name: str, evidence: str) -> None:
        signals.append({"signal": name, "evidence": evidence})

    if metrics.get("filler_rate", 0) > 4:
        add("口癖密度偏高", f"{metrics['filler_rate']:.1f} 次/100 字")
    if metrics.get("long_pause_count", 0) >= 2 or metrics.get("max_pause", 0) >= 3:
        add("长停顿偏多", f"最长停顿 {metrics.get('max_pause', 0):.1f} 秒，≥1.5 秒停顿 {metrics.get('long_pause_count', 0)} 次")
    if metrics.get("latency", 0) > 2.5:
        add("开口延迟偏长", f"平均听完问题后 {metrics['latency']:.1f} 秒才开口")
    if 0 < metrics.get("overall_rate", 0) < 180:
        add("整体语速偏慢", f"{metrics['overall_rate']:.0f} 字/分，低于面试舒适区 200–280")
    if metrics.get("self_correction", 0) >= 2:
        add("自我更正频繁", f"{metrics['self_correction']} 次“不对/重来/应该是”")
    if metrics.get("hedge_rate", 0) > 1.5:
        add("模糊限定词偏多", f"{metrics['hedge_rate']:.1f} 次/100 字（可能/应该/好像）")
    if acoustic and acoustic.get("available"):
        if acoustic.get("f0_cv", 0) > 0.25:
            add("音高波动偏大", f"F0 变异系数 {acoustic['f0_cv']:.2f}")
        if acoustic.get("intensity_cv", 0) > 0.30:
            add("音量波动偏大", f"强度变异系数 {acoustic['intensity_cv']:.2f}")
    return signals


def nervous_score(signals: list[dict]) -> tuple[int, str]:
    score = min(100, len(signals) * 16)
    if len(signals) >= 5:
        score = min(100, score + 10)
    return score, nervous_label(score)


def nervous_label(score: int) -> str:
    if score >= 64:
        return "高信号"
    if score >= 32:
        return "中信号"
    return "低信号"


def aggregate(answers: list[dict], segments: list[dict], acoustic: dict | None = None) -> dict:
    cand_segs = [s for s in segments if s["speaker"] == "candidate"]
    talk_time = sum(max(0.0, s["end"] - s["start"]) for s in cand_segs)
    total = max((s["end"] for s in segments), default=0.0)
    total_units = sum(count_units(s["text"]) for s in cand_segs)
    total_fillers = sum(count_filler_chars(s["text"]) + count_filler_words(s["text"]) for s in cand_segs)
    filler_rate = total_fillers / max(1, total_units) * 100
    rates = [a["metrics"]["rate"] for a in answers if a.get("metrics") and a["metrics"]["rate"] > 0]
    latencies = [a["metrics"]["latency"] for a in answers if a.get("metrics")]
    pauses = [a["metrics"]["pause_total"] for a in answers if a.get("metrics")]
    durations = [a["metrics"]["duration"] for a in answers if a.get("metrics")]
    fluencies = [a["metrics"]["fluency"]["total"] for a in answers if a.get("metrics")]

    rate_cv = 0.0
    if len(rates) >= 2 and statistics.mean(rates) > 0:
        rate_cv = statistics.pstdev(rates) / statistics.mean(rates)

    weighted_fluency = 0.0
    weight = 0.0
    for a in answers:
        m = a.get("metrics")
        if not m:
            continue
        w = max(1.0, m["duration"])
        weighted_fluency += m["fluency"]["total"] * w
        weight += w
    weighted_fluency = weighted_fluency / weight if weight else 0.0

    agg = {
        "answer_count": len(answers),
        "total_duration": round(total, 1),
        "talk_time": round(talk_time, 1),
        "talk_ratio": round(talk_time / total * 100, 1) if total > 0 else 0.0,
        "total_units": total_units,
        "overall_rate": round(total_units / (talk_time / 60), 1) if talk_time > 0 else 0.0,
        "filler_rate": round(filler_rate, 2),
        "avg_latency": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "max_latency": round(max(latencies), 2) if latencies else 0.0,
        "pause_total": round(sum(pauses), 1),
        "pause_ratio": round(sum(pauses) / talk_time * 100, 1) if talk_time > 0 else 0.0,
        "avg_answer_sec": round(statistics.mean(durations), 1) if durations else 0.0,
        "rate_cv": round(rate_cv, 3),
        "fluency": round(weighted_fluency, 1),
        "fluency_label": _fluency_label(weighted_fluency),
        "acoustic": acoustic or {"available": False, "reason": "未提供音频或未安装 parselmouth"},
    }

    signals = nervous_signals(agg, agg["acoustic"])
    if rate_cv > 0.3:
        signals.append({"signal": "语速波动大", "evidence": f"各题语速变异系数 {rate_cv:.2f}"})
    score, label = nervous_score(signals)
    # 口癖极多、整体语速过慢，单独加权，避免“只有一个信号”被低估
    if filler_rate > 8:
        score = min(100, score + 12)
    if 0 < agg["overall_rate"] < 170:
        score = min(100, score + 8)
    agg["nervous_signals"] = signals
    agg["nervous_score"] = score
    agg["nervous_label"] = nervous_label(score)
    return agg


def _fluency_label(score: float) -> str:
    if score >= 82:
        return "流利"
    if score >= 68:
        return "基本流利"
    if score >= 52:
        return "有卡顿"
    return "明显不流利"


def acoustic_features(audio_path: str | Path, intervals: list[tuple[float, float]]) -> dict:
    """可选：用 Praat/parselmouth 提取音高、强度波动。

    只对“我”的语音区间提取，避免面试官声音污染。未安装依赖时返回 available=False。
    """
    try:
        import numpy as np
        import parselmouth
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": f"未安装 parselmouth/numpy: {exc}"}

    path = Path(audio_path)
    if not path.exists():
        return {"available": False, "reason": "音频文件不存在"}

    try:
        snd = parselmouth.Sound(str(path))
        f0_values: list[float] = []
        intensity_values: list[float] = []
        for start, end in intervals:
            start = max(0.0, float(start))
            end = min(float(snd.duration), float(end))
            if end - start < 0.4:
                continue
            part = snd.extract_part(from_time=start, to_time=end, preserve_times=False)
            pitch = part.to_pitch(time_step=0.01, pitch_floor=75, pitch_ceiling=500)
            vals = pitch.selected_array["frequency"]
            vals = vals[vals > 0]
            if len(vals):
                f0_values.extend(vals.tolist())
            try:
                intensity = part.to_intensity(minimum_pitch=75)
                iv = intensity.values[0]
                iv = iv[~np.isnan(iv)]
                intensity_values.extend(iv.tolist())
            except Exception:
                pass
        if len(f0_values) < 20:
            return {"available": False, "reason": "有效语音太短，无法提取音高"}
        f0 = np.array(f0_values, dtype=float)
        out = {
            "available": True,
            "f0_mean": round(float(f0.mean()), 1),
            "f0_std": round(float(f0.std()), 1),
            "f0_cv": round(float(f0.std() / f0.mean()), 3) if f0.mean() else 0.0,
            "voiced_ratio": None,
        }
        if intensity_values:
            iv = np.array(intensity_values, dtype=float)
            out["intensity_mean"] = round(float(iv.mean()), 1)
            out["intensity_std"] = round(float(iv.std()), 1)
            out["intensity_cv"] = round(float(iv.std() / abs(iv.mean())), 3) if iv.mean() else 0.0
        return out
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": f"声学分析失败: {exc}"}
