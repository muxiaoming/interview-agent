"""把结构化结果渲染成 Markdown 报告。"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .markdown_view import render_markdown, render_standalone_html
from .textutil import fmt_duration, fmt_ts, pct, pretty_text

_REPORT_TITLES = {
    "01_原始转录.md": "01 原始转录",
    "02_归一化转录.md": "02 问答实录",
    "03_问题与回答质量.md": "03 问题与回答质量",
    "04_提升清单.md": "04 提升清单",
    "05_表达与状态分析.md": "05 表达与状态分析",
    "06_综合复盘.md": "06 综合复盘",
}


def _cell(text: str, limit: int = 80) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip().replace("|", "\\|")
    return t[:limit] + ("…" if len(t) > limit else "")


def _header(title: str, meta: dict, extra: str = "") -> str:
    rows = [
        f"| 项目 | 内容 |",
        f"| --- | --- |",
        f"| 公司 | {_cell(meta.get('company') or '—', 40)} |",
        f"| 岗位 | {_cell(meta.get('role') or '—', 40)} |",
        f"| 轮次 | {_cell(meta.get('round') or '—', 20)} |",
        f"| 面试时间 | {_cell(meta.get('created_at', ''), 30)} |",
        f"| 录音来源 | {_cell(meta.get('source_name') or '—', 60)} |",
        f"| 会话 ID | `{meta.get('id', '')}` |",
    ]
    return f"# {title}\n\n" + "\n".join(rows) + ("\n\n" + extra if extra else "") + "\n\n---\n\n"


def _banner(analysis: dict) -> str:
    if analysis.get("llm_used"):
        return "> 分析模式：AI 语义复盘 + 规则指标。\n\n"
    note = "> 分析模式：规则调试版（仅当显式设置 `INTERVIEW_REPORT_MODE=rules` 时使用）。\n"
    if analysis.get("llm_error"):
        note += f">\n> LLM 调用失败：{_cell(analysis['llm_error'], 160)}\n"
    return note + "\n"


def _pct(x, digits=1) -> str:
    try:
        return f"{float(x):.{digits}f}%"
    except Exception:
        return "—"


def render_raw(meta: dict, segments: list[dict], analysis: dict) -> str:
    dur = max((s["end"] for s in segments), default=0)
    counts = Counter(s["speaker"] for s in segments)
    filtered = analysis.get("filtered_hallucinations") or []
    filter_note = (
        f"已自动剔除 **{len(filtered)}** 处已知 Whisper 字幕幻觉（如“请不吝点赞…”，原句保留在 `transcript.filtered.json`）。"
        if filtered
        else ""
    )
    if analysis.get("corrected"):
        source_note = (
            "本文件是**逐段校正稿**：在 ASR 原始转写基础上做了术语和语义校正，"
            "保留原分段与时间戳，不删句、不合并；未改动的 ASR 原文保留在 "
            "`transcript.raw.json`，可用于追溯。"
        )
    else:
        source_note = "本文件保留 ASR 原始输出，**不做语义删改**，用于核对与追溯。"
    intro = (
        f"{source_note}{filter_note}\n\n"
        f"- 总时长：{fmt_duration(dur)}\n"
        f"- 面试官发言：{counts.get('interviewer', 0)} 段\n"
        f"- 我的发言：{counts.get('candidate', 0)} 段\n"
        f"- 未识别说话人：{counts.get('unknown', 0)} 段\n\n"
    )
    body = []
    for s in segments:
        who = {"interviewer": "面试官", "candidate": "我"}.get(s["speaker"], "未知")
        body.append(f"**[{fmt_ts(s['start'])}] {who}**：{pretty_text(s['text'])}")
    return _header("01 原始转录", meta, intro) + "\n\n".join(body) + "\n"


def render_normalized(meta: dict, norm_segments: list[dict], norm_stats: dict, analysis: dict) -> str:
    llm_used = bool(analysis.get("llm_used"))
    draft_note = (
        "当前是待确认的转写稿，`03 问题与回答质量` 等 AI 报告尚未生成。"
        if norm_stats.get("draft")
        else "相关疑点保留在 `03 问题与回答质量` 中。"
    )
    fact_note = (
        "已做 AI 术语/语义校正，但仍可能有漏改或改错，请人工确认。"
        if llm_used
        else "**未改动事实**：口误与事实性错误不会被静默改写。"
    )
    intro = (
        "已删除：语气词（嗯/啊/呃/额/哦）、无意义重复（那个那个、就是就是）、结巴式重复。\n\n"
        f"{fact_note}{draft_note}\n\n"
        "同一位说话人连续说的话已合并成完整的问题/回答；只展示有效问答，逐句原文见 `01 原始转录`。\n\n"
        f"- 清洗前字数（中文按字/英文按词）：{norm_stats.get('units_before', 0)}\n"
        f"- 清洗后字数：{norm_stats.get('units_after', 0)}\n"
        f"- 删除语气词：{norm_stats.get('filler_chars_removed', 0)} 处\n"
        f"- 删除口头禅（那个/这个/就是）：{norm_stats.get('discourse_fillers_removed', 0)} 处\n"
        f"- 合并重复短语：{norm_stats.get('repeated_phrases_collapsed', 0)} 处\n"
        f"- 合并结巴重复：{norm_stats.get('stutter_collapsed', 0)} 处\n"
        f"- 技术术语修正：{norm_stats.get('term_replacements', 0)} 处\n"
        f"- AI 校正：{norm_stats.get('llm_changed', 0)} 段\n"
        f"- 归一化方式：{meta.get('normalization', 'rules')}\n"
    )
    if norm_stats.get("llm_error"):
        intro += f"\n> AI 校正失败：{_cell(norm_stats['llm_error'], 160)}\n"
    if norm_stats.get("draft") and not llm_used:
        intro += "\n> 当前仅完成转写与规则整理，**尚未调用大模型**；请人工确认 02 后再生成复盘。\n"
    body = []
    qa_turns = analysis.get("qa") or []
    if qa_turns:
        for q in qa_turns:
            body.append(
                f"### Q{q['id']} · [{fmt_ts(q['start'])}]\n\n"
                f"**面试官**：{pretty_text(q['question'])}\n\n"
                f"**我**：{pretty_text(q['answer'])}"
            )
    else:
        # 兼容旧会话：没有 qa 结构时退回逐段展示。
        for s in norm_segments:
            who = {"interviewer": "面试官", "candidate": "我"}.get(s["speaker"], "未知")
            body.append(f"**[{fmt_ts(s['start'])}] {who}**：{pretty_text(s['text'])}")
    return _header("02 问答实录", meta, intro) + "\n\n".join(body) + "\n"


def render_questions(meta: dict, analysis: dict, agg: dict) -> str:
    qs = analysis.get("questions", [])
    cats = analysis.get("categories", {})
    intro = _banner(analysis)
    intro += f"共识别 **{len(qs)}** 个问题。\n\n"
    if cats:
        intro += "| 类型 | 数量 |\n| --- | --- |\n"
        for cat, n in sorted(cats.items(), key=lambda x: -x[1]):
            intro += f"| {cat} | {n} |\n"
        intro += "\n"
    intro += "已过滤问候、确认、设备检查等非有效问答；只对有效问答评分。\n\n"

    table = "| # | 时间 | 类型 | 问题 | 质量 | 主要问题 |\n| --- | --- | --- | --- | --- | --- |\n"
    for q in qs:
        quality = "—" if q["quality"] is None else f"{q['quality']:.1f}/5"
        issue = q["issues"][0] if q["issues"] else "—"
        table += (
            f"| {q['id']} | {fmt_ts(q['start'])} | {q['category']} | {_cell(q['question'], 48)} | "
            f"{quality} | {_cell(issue, 40)} |\n"
        )

    details = "\n---\n\n## 逐题复盘\n\n"
    for q in qs:
        m = q["metrics"]
        details += f"### Q{q['id']} · {q['category']} · [{fmt_ts(q['start'])}]\n\n"
        details += f"**问题**：{q['question']}\n\n"
        details += f"**我的回答（节选）**：{q['answer_preview']}\n\n"
        quality = "不评分" if q["quality"] is None else f"{q['quality']:.1f} / 5"
        score_label = "AI 评分" if q.get("llm") else "规则评分"
        details += (
            f"**{score_label}**：{quality}　"
            f"时长 {m['duration']:.0f}s　语速 {m['rate']:.0f} 字/分　"
            f"口癖 {m['filler_rate']:.1f}/100 字　停顿占比 {m['pause_ratio']:.1f}%　"
            f"开口延迟 {m['latency']:.1f}s\n\n"
        )
        if q["strengths"]:
            details += "**做得好的**：\n" + "\n".join(f"- {x}" for x in q["strengths"]) + "\n\n"
        if q["issues"]:
            details += "**问题**：\n" + "\n".join(f"- {x}" for x in q["issues"]) + "\n\n"
        details += f"**改进建议**：{q['suggestion']}\n\n"
        llm_q = q.get("llm")
        if llm_q:
            details += "**AI 复盘**：\n\n"
            if llm_q.get("summary"):
                details += f"- 概述：{llm_q['summary']}\n"
            if llm_q.get("missing_points"):
                details += "- 遗漏点：\n" + "".join(f"  - {x}\n" for x in llm_q["missing_points"])
            if llm_q.get("better_outline"):
                details += "- 更好的回答提纲：\n" + "".join(f"  {i}. {x}\n" for i, x in enumerate(llm_q["better_outline"], 1))
            if llm_q.get("followup_risk"):
                details += f"- 可能的追问：{llm_q['followup_risk']}\n"
            details += "\n"
        details += "---\n\n"

    preference = "## 面试官偏好（本场）\n\n"
    if cats:
        top = sorted(cats.items(), key=lambda x: -x[1])[:3]
        preference += "本场问题集中在：" + "、".join(f"{c}（{n}）" for c, n in top) + "。\n\n"
    weak = [q for q in qs if q["quality"] is not None and q["quality"] <= 3]
    if weak:
        preference += "回答质量偏低的题目：\n\n"
        for q in weak[:5]:
            preference += f"- Q{q['id']} {q['category']}：{_cell(q['question'], 60)}（{q['quality']:.1f}/5）\n"
        preference += "\n"

    return _header("03 问题与回答质量", meta, intro) + table + details + preference


def render_improvements(meta: dict, analysis: dict, agg: dict) -> str:
    qs = analysis.get("questions", [])
    intro = _banner(analysis)
    intro += "按“影响下一场面试的程度”排序，优先做 P0。\n\n"

    rows = []
    seen = set()
    for q in qs:
        for issue in q["issues"]:
            if issue in seen:
                continue
            seen.add(issue)
            rows.append((issue, q, q["suggestion"]))
    rows.sort(key=lambda r: (r[1]["quality"] if r[1]["quality"] is not None else 5))

    table = "| 优先级 | 短板 | 证据（题号/时间） | 训练动作 | 验收标准 |\n| --- | --- | --- | --- | --- |\n"
    for i, (issue, q, suggestion) in enumerate(rows[:10]):
        priority = "P0" if i < 3 else ("P1" if i < 6 else "P2")
        table += (
            f"| {priority} | {_cell(issue, 44)} | Q{q['id']} @ {fmt_ts(q['start'])} | "
            f"{_cell(suggestion, 60)} | 下一场同类题不重复出现 |\n"
        )
    if not rows:
        table += "| — | 本场没有触发明显短板 | — | — | — |\n"

    plan = "## 未来 7 天训练计划\n\n"
    for i, item in enumerate(analysis.get("plan", [])[:6], 1):
        plan += f"{i}. {item}\n"
    if agg.get("fluency", 100) < 68:
        plan += "\n> 表达优先级：本场流利度偏低，建议每天 10 分钟“无口癖 + 停顿”训练，再练内容。\n"
    if agg.get("avg_latency", 0) > 2.5:
        plan += "\n> 开场延迟偏高：用“复述问题 + 结论先行”强制自己 1 秒内开口。\n"

    bank = "## 需要沉淀的素材\n\n"
    bank += "- 3 个核心项目：背景、你的动作、量化结果、踩坑与复盘，各 90 秒版本。\n"
    bank += "- 5 个行为面故事：冲突、失败、压力、主动性、跨团队协作。\n"
    bank += "- 2 个反问：团队当前最大技术挑战、岗位 6 个月期望。\n"
    bank += "- 1 份“不知道”模板：承认边界 → 相邻经验 → 学习路径。\n"

    return _header("04 提升清单", meta, intro) + table + "\n\n" + plan + "\n" + bank


def render_delivery(meta: dict, analysis: dict, agg: dict) -> str:
    qs = [q for q in analysis.get("questions", []) if q.get("metrics")]
    intro = _banner(analysis)
    intro += (
        "> 说明：流利度和紧张度是**可观察的表达信号**，不是心理诊断；单场噪声较大，建议看多场趋势。\n\n"
        "## 核心指标\n\n"
        "| 指标 | 数值 | 参考 |\n| --- | --- | --- |\n"
        f"| 流利度 | **{agg.get('fluency', 0):.1f}/100**（{agg.get('fluency_label', '—')}） | ≥82 流利，68–81 基本流利，52–67 有卡顿 |\n"
        f"| 紧张信号 | **{agg.get('nervous_score', 0)}/100**（{agg.get('nervous_label', '—')}） | 越低越好 |\n"
        f"| 整体语速 | {agg.get('overall_rate', 0):.0f} 字/分 | 中文面试 200–280 较舒适 |\n"
        f"| 口癖密度 | {agg.get('filler_rate', 0):.1f} 次/100 字 | <2 好，2–4 可接受，>4 偏高 |\n"
        f"| 停顿占比 | {agg.get('pause_ratio', 0):.1f}% | <10% 好，>20% 偏多 |\n"
        f"| 平均开口延迟 | {agg.get('avg_latency', 0):.1f}s | <1.5s 好，>2.5s 偏慢 |\n"
        f"| 我的说话占比 | {agg.get('talk_ratio', 0):.1f}% | 面试中 60–75% 常见 |\n"
        f"| 语速波动 | {agg.get('rate_cv', 0):.2f} | <0.25 稳定 |\n"
        f"| 平均单题时长 | {agg.get('avg_answer_sec', 0):.0f}s | 60–180s 常见 |\n"
    )

    subs = ["rate_score", "filler_score", "pause_score", "repetition_score", "latency_score", "total"]
    labels = {"rate_score": "语速", "filler_score": "口癖", "pause_score": "停顿", "repetition_score": "重复/更正", "latency_score": "开口速度", "total": "综合"}
    intro += "\n## 流利度分项（按题平均）\n\n| 分项 | 得分 |\n| --- | --- |\n"
    for key in subs:
        vals = [q["metrics"]["fluency"][key] for q in qs]
        avg = sum(vals) / len(vals) if vals else 0
        intro += f"| {labels[key]} | {avg:.1f}/100 |\n"

    signals = agg.get("nervous_signals", [])
    nervous = "\n## 紧张信号明细\n\n"
    if signals:
        nervous += "| 信号 | 证据 |\n| --- | --- |\n"
        for s in signals:
            nervous += f"| {_cell(s['signal'], 30)} | {_cell(s['evidence'], 60)} |\n"
    else:
        nervous += "本场没有触发明显紧张信号。\n"

    ac = agg.get("acoustic") or {}
    acoustic = "\n## 声学特征\n\n"
    if ac.get("available"):
        acoustic += (
            "| 指标 | 数值 |\n| --- | --- |\n"
            f"| 基频均值 F0 | {ac.get('f0_mean', '—')} Hz |\n"
            f"| 基频变异系数 | {ac.get('f0_cv', '—')} |\n"
            f"| 强度变异系数 | {ac.get('intensity_cv', '—')} |\n"
        )
        acoustic += "\n> F0/强度波动只能作为紧张或情绪唤醒的弱信号，需结合内容与多场趋势看。\n"
    else:
        acoustic += f"未启用：{ac.get('reason', '无音频')}\n"

    per = "\n## 逐题表达（按流利度升序）\n\n| # | 题号/类型 | 语速 | 口癖 | 停顿占比 | 开口延迟 | 流利度 |\n| --- | --- | --- | --- | --- | --- | --- |\n"
    for q in sorted(qs, key=lambda x: x["metrics"]["fluency"]["total"])[:10]:
        m = q["metrics"]
        per += (
            f"| {q['id']} | {q['category']} | {m['rate']:.0f} | {m['filler_rate']:.1f} | "
            f"{m['pause_ratio']:.1f}% | {m['latency']:.1f}s | {m['fluency']['total']:.1f} |\n"
        )

    drills = (
        "\n## 训练动作\n\n"
        "1. **口癖替换**：录 3 分钟项目介绍，所有“嗯/那个/就是”改成 0.5 秒停顿；回听计数。\n"
        "2. **开口速度**：让朋友随机问 10 个问题，要求 1 秒内先给结论。\n"
        "3. **语速稳定**：同一段答案用 200/240/280 字/分各讲一遍，找最舒服的档位。\n"
        "4. **长停顿管理**：超过 2 秒的停顿改成“我整理一下，分两点说”。\n"
    )
    return _header("05 表达与状态分析", meta, intro) + nervous + acoustic + per + drills


def render_review(meta: dict, analysis: dict, agg: dict) -> str:
    qs = [q for q in analysis.get("questions", []) if q.get("quality") is not None]
    avg_quality = sum(q["quality"] for q in qs) / len(qs) if qs else 0
    avg_struct = sum(1 for q in qs if q["metrics"]["structure"] >= 2) / len(qs) * 100 if qs else 0
    avg_numbers = sum(1 for q in qs if q["metrics"]["numbers"] >= 1) / len(qs) * 100 if qs else 0

    intro = _banner(analysis)
    intro += (
        "## 总评分卡\n\n"
        "| 维度 | 分数 | 依据 |\n| --- | --- | --- |\n"
        f"| 内容质量 | {avg_quality * 20:.0f}/100 | 逐题质量均分 {avg_quality:.1f}/5 |\n"
        f"| 结构 | {avg_struct:.0f}/100 | {avg_struct:.0f}% 的回答出现≥2 个结构词 |\n"
        f"| 深度 | {avg_numbers:.0f}/100 | {avg_numbers:.0f}% 的回答至少含 1 个数据 |\n"
        f"| 表达 | {agg.get('fluency', 0):.0f}/100 | 语速/口癖/停顿/重复/开口速度加权 |\n"
        f"| 稳定度 | {100 - agg.get('nervous_score', 0):.0f}/100 | 100 - 紧张信号分 |\n"
    )
    intro += "\n> 分数用于横向比较多场趋势，不是绝对能力评价。\n\n"

    summary = f"## 一句话总结\n\n{analysis.get('summary', '')}\n\n"
    strengths = "## 本场优势\n\n" + ("\n".join(f"- {x}" for x in analysis.get("strengths", [])) or "- 暂未识别出稳定优势") + "\n\n"
    weaknesses = "## 本场短板\n\n" + ("\n".join(f"- {x}" for x in analysis.get("weaknesses", [])) or "- 暂未识别出明显短板") + "\n\n"
    plan = "## 下一步行动\n\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(analysis.get("plan", []), 1)) + "\n\n"

    checklist = (
        "## 下一场前的 10 分钟自检\n\n"
        "- [ ] 3 个核心项目各讲一遍，计时 90 秒内\n"
        "- [ ] 5 个行为面故事各讲一遍，含结果数字\n"
        "- [ ] 打开录音，确认双轨/麦克风正常，试录 10 秒回放\n"
        "- [ ] 关蓝牙、关低电量、开勿扰\n"
        "- [ ] 准备 2 个反问\n"
        "- [ ] 会前 1 分钟开始录音\n"
    )

    llm_block = ""
    if analysis.get("llm_used"):
        llm_block = "\n## AI 整体评价\n\n" + str(analysis.get("summary", "")) + "\n"
    return _header("06 综合复盘", meta, intro) + summary + strengths + weaknesses + plan + checklist + llm_block


def render_cross(cross: dict, sessions: list[dict]) -> str:
    head = "# 跨场共性分析\n\n"
    head += "> 数据来源：本地所有已完成会话。场次越多，共性越可靠。\n\n"
    head += f"- 场次：{cross.get('session_count', 0)}\n- 问题总数：{cross.get('question_count', 0)}\n\n"
    if not cross.get("llm_used"):
        head += "> 当前为规则调试模式：以下为规则聚合；AI 报告模式会生成语义级共性总结。\n\n"

    trend = "## 场次趋势\n\n| 日期 | 公司/岗位 | 问题数 | 流利度 | 口癖/100字 | 紧张信号 | 说话占比 |\n| --- | --- | --- | --- | --- | --- | --- |\n"
    for t in cross.get("trend", []):
        trend += (
            f"| {t['date']} | {_cell(t['company'] + '/' + t['role'], 30)} | {t['questions']} | "
            f"{t['fluency']:.1f} | {t['filler_rate']:.1f} | {t['nervous_score']} | {t['talk_ratio']:.0f}% |\n"
        )

    cats = "## 问题类型分布\n\n| 类型 | 数量 |\n| --- | --- |\n"
    for cat, n in cross.get("categories", {}).items():
        cats += f"| {cat} | {n} |\n"

    rq = "## 高频问题\n\n| 问题 | 类型 | 出现场次 | 平均质量 |\n| --- | --- | --- | --- |\n"
    for c in cross.get("recurring_questions", []):
        q = "—" if c.get("avg_quality") is None else f"{c['avg_quality']:.1f}/5"
        rq += f"| {_cell(c['representative'], 60)} | {c['category']} | {c['sessions']} | {q} |\n"

    rw = "## 反复出现的短板\n\n| 短板 | 出现场次 |\n| --- | --- |\n"
    for w in cross.get("recurring_weaknesses", []):
        rw += f"| {_cell(w['issue'], 50)} | {w['count']} |\n"

    summary = f"## 共性总结\n\n{cross.get('summary') or '（配置 LLM 后生成）'}\n\n"
    gaps = "## 系统性短板\n\n" + ("\n".join(f"- {x}" for x in cross.get("systemic_gaps", [])) or "- 待积累更多场次") + "\n\n"
    plan = "## 2–4 周训练计划\n\n" + ("\n".join(f"{i}. {x}" for i, x in enumerate(cross.get("plan", []), 1)) or "- 待生成") + "\n"

    return head + trend + "\n" + cats + "\n" + rq + "\n" + rw + "\n" + summary + gaps + plan


def write_session_reports(sess_dir: str | Path, meta: dict, segments: list[dict], norm_segments: list[dict], norm_stats: dict, analysis: dict, agg: dict) -> list[Path]:
    d = Path(sess_dir)
    files = {
        "01_原始转录.md": render_raw(meta, segments, analysis),
        "02_归一化转录.md": render_normalized(meta, norm_segments, norm_stats, analysis),
        "03_问题与回答质量.md": render_questions(meta, analysis, agg),
        "04_提升清单.md": render_improvements(meta, analysis, agg),
        "05_表达与状态分析.md": render_delivery(meta, analysis, agg),
        "06_综合复盘.md": render_review(meta, analysis, agg),
    }
    out = []
    for name, text in files.items():
        p = d / name
        p.write_text(text, encoding="utf-8")
        subtitle = " · ".join(
            part for part in (
                meta.get("company"),
                meta.get("role"),
                meta.get("round"),
                (meta.get("created_at") or "")[:16].replace("T", " "),
            ) if part
        )
        p.with_suffix(".html").write_text(
            render_standalone_html(
                _REPORT_TITLES.get(name, name.removesuffix(".md")),
                subtitle or "面试复盘报告",
                render_markdown(text),
            ),
            encoding="utf-8",
        )
        out.append(p)
    return out


def write_draft_reports(
    sess_dir: str | Path,
    meta: dict,
    segments: list[dict],
    norm_segments: list[dict],
    norm_stats: dict,
    filtered_hallucinations: list[dict] | None = None,
    corrected: bool = False,
) -> list[Path]:
    """只生成 01/02，不调用 LLM，也不生成 03–06。"""
    from .analyze import categorize, pair_qa

    d = Path(sess_dir)
    qa = []
    for pair in pair_qa(segments, display_segments=norm_segments):
        if not pair.get("question") or not pair.get("answer") or categorize(pair["question"]) == "寒暄":
            continue
        qa.append(
            {
                "id": len(qa) + 1,
                "start": pair["question_segments"][0]["start"],
                "end": pair["answer_segments"][-1]["end"],
                "question": pair["question"],
                "answer": pair["answer"],
            }
        )
    files = {
        "01_原始转录.md": render_raw(
            meta,
            segments,
            {
                "llm_used": False,
                "filtered_hallucinations": filtered_hallucinations or [],
                "corrected": corrected,
            },
        ),
        "02_归一化转录.md": render_normalized(
            meta,
            norm_segments,
            {**norm_stats, "draft": True},
            {"qa": qa, "llm_used": bool(meta.get("llm_used"))},
        ),
    }
    out: list[Path] = []
    subtitle = " · ".join(
        part
        for part in (
            meta.get("company"),
            meta.get("role"),
            meta.get("round"),
            (meta.get("created_at") or "")[:16].replace("T", " "),
        )
        if part
    ) or "面试复盘报告"
    for name, text in files.items():
        p = d / name
        p.write_text(text, encoding="utf-8")
        p.with_suffix(".html").write_text(
            render_standalone_html(
                _REPORT_TITLES.get(name, name.removesuffix(".md")),
                subtitle,
                render_markdown(text),
            ),
            encoding="utf-8",
        )
        out.append(p)
    return out
