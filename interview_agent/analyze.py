"""面试问答配对、分类、规则分析、LLM 语义增强。"""
from __future__ import annotations

import re
from collections import Counter

from . import metrics as metrics_mod
from .llm import LLM, LLMError
from .textutil import coverage, jaccard, pretty_text, question_key

CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("寒暄", ["今天就到这里", "后续 hr", "后续hr", "保持联系", "再见", "辛苦你", "谢谢你来"]),
    ("自我介绍", ["自我介绍", "介绍一下自己", "简单介绍", "介绍下自己"]),
    ("反问", ["你有什么问", "想问我", "有什么问题问", "反问"]),
    ("动机/薪资", ["薪资", "期望", "offer", "入职", "离职", "为什么选择", "职业规划", "为什么离开", "换工作"]),
    (
        "行为面",
        ["冲突", "失败", "缺点", "优点", "团队", "加班", "压力", "成就", "挑战", "沟通", "最难", "挫折", "协作", "领导"],
    ),
    ("系统设计", ["设计一个", "设计一下", "架构", "高并发", "分布式", "亿级", "如何设计", "方案设计", "系统设计"]),
    ("算法", ["算法", "复杂度", "手写", "代码题", "leetcode", "排序", "动态规划", "二叉树", "链表"]),
    (
        "技术基础",
        [
            "jvm", "gc", "java", "索引", "事务", "tcp", "http", "缓存", "消息队列", "线程", "锁",
            "spring", "react", "vue", "mysql", "redis", "kafka", "操作系统", "网络", "幂等", "数据库",
        ],
    ),
    ("项目", ["项目", "经历", "负责", "做过", "难点", "亮点", "落地", "业务", "系统", "回调", "对账", "支付", "渠道"]),
]


def categorize(question: str) -> str:
    q = question.lower()
    for category, words in CATEGORY_RULES:
        for w in words:
            if w.lower() in q:
                return category
    return "其他"


_SOFT_ACK = re.compile(
    r"^(?:(?:对|对呀|对的|嗯|嗯嗯|好的|好嘞|好好|好|可以|行|明白|明白的|是|是的|OK|ok|谢谢|稍等|等一下|没问题|哦|噢)[，,。.!！?？~\s]*)+$"
)
_DEVICE_TALK = re.compile(
    r"能听(见|到|清)|听得到|摄像头|麦克风|声音(清楚|可以|怎么|正常)|信号|卡不卡|画面|开始吧|准备好了|先不用|静音|打开视频|"
    r"先这样|今天就到这里|今天先这样|拜拜|再见|下次再聊|介绍完了|咱们开始"
)
_QUESTION_HINT = re.compile(
    r"[?？]|怎么|为什么|为啥|如何|什么|哪些|哪个|多少|多久|是否|有没有|能不能|可不可以|会不会|"
    r"讲一下|讲一讲|讲讲|介绍一下|介绍下|说说|说一下|聊聊|谈谈|举例|举个例子|展开|具体(讲|说|聊)|然后呢|"
    r"区别|对比|设计一个|设计一下|实现一下|你怎么|你负责|你做|你有|问一下|问你|介绍"
)
_QUESTION_END = re.compile(r"(吗|呢)[?？]?$")
_CANDIDATE_QUESTION = re.compile(
    r"^(?:我想问|我问一下|请问|反问|我这边想问|我也有一个问题|"
    r"(?:你|您|那|那么|这个|那个|是不是|为什么|怎么|如何|能不能|可不可以|要不要).*[?？]\s*$)"
)
_CANDIDATE_CLARIFY = re.compile(r"您的意思|你是说|您是说|什么意思|没太懂|不太明白|能再说|再说一遍|确认一下")
_SOFT_ACK_EXTRA = re.compile(r"^(我想想|让我想想|稍等|稍微等一下|嗯哼|好好|好的好的)[，,。.!！?？~\s]*$")


def _join_spoken(parts: list[str]) -> str:
    """把连续语音片段排成自然句子：去掉中文间空格，片段间补逗号。"""
    out = ""
    for part in parts:
        part = pretty_text(part)
        if not part:
            continue
        if not out:
            out = part
        elif out[-1] in "，。！？；：、,.!?;:" or part[0] in "，。！？；：、,.!?;:":
            out += part
        else:
            out += "，" + part
    return out


def _finish_sentence(text: str, question: bool = False) -> str:
    text = pretty_text(text)
    if not text or text[-1] in "。！？.!?…":
        return text
    return text + ("？" if question and _QUESTION_HINT.search(text) else "。")


def _is_question(text: str) -> bool:
    text = (text or "").strip()
    if not text or _SOFT_ACK.match(text) or _DEVICE_TALK.search(text):
        if _DEVICE_TALK.search(text):
            # 一次连续说话可能把“摄像头/声音”之类的设备闲聊和真正的问题
            # 合并到同一个 turn 里；去掉设备闲聊关键字后再判断，避免把
            # “先做一下自我介绍”这种真正的问题整段丢掉。
            text = _DEVICE_TALK.sub("", text).strip()
            if not text:
                return False
        else:
            return False
    return bool(_QUESTION_HINT.search(text) or _QUESTION_END.search(text))


def pair_qa(segments: list[dict], display_segments: list[dict] | None = None) -> list[dict]:
    """把连续说话轮次切成 Q/A 对。

    - 同一说话人的连续 ASR 段先合并为“轮次”，避免一句话被拆成多个问题。
    - 候选人的“对/嗯/好的/可以”等短应答不结束当前问题；问题与回答都保留完整文本。
    - display_segments 若提供（同长度、同顺序），用于展示；metrics 仍使用原始分段。
    """
    display = display_segments if display_segments and len(display_segments) == len(segments) else segments
    turns: list[dict] = []
    for raw, shown in zip(segments, display):
        speaker = raw.get("speaker", "unknown")
        if speaker == "unknown" and turns:
            speaker = turns[-1]["speaker"]
        if turns and turns[-1]["speaker"] == speaker:
            turns[-1]["raw"].append(raw)
            turns[-1]["shown"].append(shown)
        else:
            turns.append({"speaker": speaker, "raw": [raw], "shown": [shown]})

    pairs: list[dict] = []
    current: dict | None = None

    def new_pair() -> dict:
        return {"question_segments": [], "answer_segments": [], "question": "", "answer": ""}

    def close() -> None:
        nonlocal current
        answer_chars = re.sub(r"[\s，,。.!！?？~]", "", (current or {}).get("answer", ""))
        if current and current["question_segments"] and current["answer_segments"] and len(answer_chars) >= 4:
            current["question"] = _finish_sentence(current["question"], question=True)
            current["answer"] = _finish_sentence(current["answer"])
            pairs.append(current)
        current = None

    for turn in turns:
        raw_parts = [str(s.get("text", "")) for s in turn["shown"]]
        text = " ".join(raw_parts).strip()
        spoken = _join_spoken(raw_parts)
        if turn["speaker"] == "candidate":
            if _SOFT_ACK.match(text) or _SOFT_ACK_EXTRA.match(text):
                continue
            if _CANDIDATE_QUESTION.match(text):
                # 候选人反问/澄清时，如果当前问题还没有回答，先保留当前问题，
                # 等面试官下一句继续把问题补全。
                if current and current["answer_segments"]:
                    close()
                continue
            if _CANDIDATE_CLARIFY.search(text):
                # 候选人只是在确认问题，不算回答；让下一个面试官问题并入当前问题。
                continue
            if current is None:
                current = new_pair()
            current["answer_segments"].extend(turn["raw"])
            current["answer"] = _join_spoken([current["answer"], spoken]) if current["answer"] else spoken
        else:
            if not _is_question(text):
                continue
            question_parts = [
                (raw_seg, shown_seg)
                for raw_seg, shown_seg in zip(turn["raw"], turn["shown"])
                if not (
                    _DEVICE_TALK.search(str(shown_seg.get("text", "")))
                    and not _QUESTION_HINT.search(
                        _DEVICE_TALK.sub("", str(shown_seg.get("text", "")))
                    )
                )
            ]
            if not question_parts:
                continue
            # 连续说话里常把“行/那个/被贴住了/时间差不多了”这类转场和真正的问题
            # 并成一轮；只保留从第一个带问题线索的片段开始的内容。
            first_q = next(
                (
                    i
                    for i, (_, seg) in enumerate(question_parts)
                    if _QUESTION_HINT.search(str(seg.get("text", "")))
                    or _QUESTION_END.search(str(seg.get("text", "")))
                ),
                0,
            )
            question_parts = question_parts[first_q:]
            if current and current["answer_segments"]:
                close()
            if current is None:
                current = new_pair()
            current["question_segments"].extend(raw_seg for raw_seg, _ in question_parts)
            question_text = _join_spoken(
                [str(shown_seg.get("text", "")) for _, shown_seg in question_parts]
            )
            current["question"] = _join_spoken([current["question"], question_text]) if current["question"] else question_text
    close()
    return pairs


def _suggestion_for(issues: list[str]) -> str:
    if not issues:
        return "保持现有表达，继续用双轨录音积累样本。"
    first = issues[0]
    mapping = {
        "回答过短，信息量不足": "用“结论 + 2 个要点 + 1 个例子”把回答撑到 60–90 秒。",
        "展开不够，缺少细节": "补上背景、你的动作、结果三个层次，避免只给结论。",
        "单题过长，重点容易散": "先给 20 秒结论，再展开两点；超过 3 分钟主动收束。",
        "缺少量化结果或具体数据": "给每个项目准备 1–2 个数字：QPS、耗时、成功率、成本、人数。",
        "结构感偏弱，建议先结论再展开": "用“首先/其次/最后”或 STAR，先说结论再解释。",
        "口癖偏多，影响专业感": "用 0.5 秒停顿替代“嗯/那个/就是”，每天 3 分钟录音自检。",
        "出现“不知道/没做过”，缺少边界与迁移思路": "承认边界 + 说一个相邻经验 + 给出学习路径，别只说不懂。",
        "听完问题后停顿偏久": "先复述问题确认考点，给自己 1 秒组织时间。",
        "回答与问题关键词重合低，可能偏题": "回答前先复述问题关键词，确认对方问的是哪一个点。",
        "模糊限定词偏多，结论不够笃定": "结论句去掉“可能/应该/好像”，不确定的地方单独说明依据。",
        "反问过短或没有反问": "准备 2 个反问：团队当前最大的技术挑战、这个岗位 6 个月的期望。",
    }
    return mapping.get(first, "针对该问题重写一版 90 秒答案，再录音回听。")


def build_analysis(
    session_id: str,
    segments: list[dict],
    normalized_segments: list[dict],
    llm: LLM | None = None,
    audio_path: str | None = None,
    strict: bool = False,
) -> tuple[dict, dict]:
    pairs = pair_qa(segments, normalized_segments)
    questions: list[dict] = []
    qa_turns: list[dict] = []

    for p in pairs:
        if not p.get("question") or not p.get("answer"):
            continue
        qtype = categorize(p["question"])
        if qtype == "寒暄":
            continue
        m = metrics_mod.answer_metrics(p["question_segments"], p["answer_segments"], qtype)
        a_text = p["answer"]
        qid = len(questions) + 1
        questions.append(
            {
                "id": qid,
                "start": p["question_segments"][0]["start"] if p["question_segments"] else p["answer_segments"][0]["start"],
                "end": p["answer_segments"][-1]["end"],
                "question": p["question"],
                "category": qtype,
                "answer_preview": a_text[:260],
                "answer_chars": m["units"],
                "metrics": m,
                "quality": m["quality"],
                "issues": m["issues"],
                "strengths": m["strengths"],
                "suggestion": _suggestion_for(m["issues"]),
            }
        )
        qa_turns.append(
            {
                "id": qid,
                "start": p["question_segments"][0]["start"] if p["question_segments"] else p["answer_segments"][0]["start"],
                "end": p["answer_segments"][-1]["end"],
                "question": p["question"],
                "answer": p["answer"],
            }
        )

    # 声学特征：只取“我”的时间段
    acoustic = {"available": False, "reason": "未提供音频文件"}
    if audio_path:
        intervals = [(s["start"], s["end"]) for s in segments if s["speaker"] == "candidate"]
        acoustic = metrics_mod.acoustic_features(audio_path, intervals)

    agg = metrics_mod.aggregate(questions, segments, acoustic)
    categories = Counter(q["category"] for q in questions)

    strengths = [s for q in questions for s in q["strengths"]]
    weaknesses = [i for q in questions for i in q["issues"]]
    analysis = {
        "session_id": session_id,
        "questions": questions,
        "qa": qa_turns,
        "categories": dict(categories),
        "aggregate": agg,
        "strengths": [x for x, _ in Counter(strengths).most_common(6)],
        "weaknesses": [x for x, _ in Counter(weaknesses).most_common(8)],
        "plan": _rule_plan(weaknesses, agg),
        "summary": _rule_summary(questions, agg),
        "llm_used": False,
    }

    if strict and (not llm or not llm.available):
        raise LLMError("AI 报告模式需要可用的 LLM")
    if llm and llm.available:
        try:
            _enrich_with_llm(analysis, llm)
            analysis["llm_used"] = True
        except LLMError as exc:
            if strict:
                raise
            analysis["llm_error"] = str(exc)

    return analysis, agg


def _rule_summary(questions: list[dict], agg: dict) -> str:
    if not questions:
        return "没有识别到完整的问答对，请检查转写是否包含说话人标签。"
    weakest = min(
        [q for q in questions if q["quality"] is not None],
        key=lambda q: q["quality"],
        default=None,
    )
    parts = [
        f"共识别 {len(questions)} 个问题，回答总时长约 {agg['talk_time'] / 60:.1f} 分钟。",
        f"整体流利度 {agg['fluency']}/100（{agg['fluency_label']}），紧张信号 {agg['nervous_label']}。",
    ]
    if weakest:
        parts.append(f"最需要补的是第 {weakest['id']} 题「{weakest['question'][:40]}」。")
    return "".join(parts)


def _rule_plan(weaknesses: list[str], agg: dict) -> list[str]:
    plan: list[str] = []
    counts = Counter(weaknesses)
    for issue, _ in counts.most_common(4):
        plan.append(_suggestion_for([issue]))
    if agg.get("filler_rate", 0) > 4:
        plan.append("每天 3 分钟“无口癖”自述：录一段项目介绍，回听只允许 0.5 秒停顿，不许“嗯/那个/就是”。")
    if agg.get("avg_latency", 0) > 2.5:
        plan.append("练 10 个高频问题的“1 秒开口”：先复述问题，再给结论。")
    if not plan:
        plan.append("把本场回答整理成 3 个可复用故事，下次面试前各讲一遍并计时。")
    return list(dict.fromkeys(plan))


def _fallback_cross(cross: dict) -> None:
    cats = list(cross.get("categories", {}).items())
    top_cat = cats[0][0] if cats else "—"
    weak = [w["issue"] for w in cross.get("recurring_weaknesses", [])[:3]]
    trend = cross.get("trend", [])
    delta = ""
    if len(trend) >= 2:
        diff = trend[-1].get("fluency", 0) - trend[0].get("fluency", 0)
        delta = f"；流利度较首场{'提升' if diff >= 0 else '下降'} {abs(diff):.1f} 分"
    cross["summary"] = (
        f"共 {cross.get('session_count', 0)} 场、{cross.get('question_count', 0)} 个问题；"
        f"问题最多的是「{top_cat}」；反复出现的短板是：{'、'.join(weak) if weak else '暂无明显重复'}{delta}。"
    )
    cross["systemic_gaps"] = weak or ["场次太少，继续积累"]
    cross["plan"] = [
        f"针对「{top_cat}」做专项题库：每类准备 3 个 90 秒答案，录音回听。",
        "把最高频的 3 个短板各配一个训练动作，连续 7 天打卡。",
        "每场面试后 24 小时内完成复盘，避免记忆衰减。",
    ]


def _enrich_with_llm(analysis: dict, llm: LLM) -> None:
    system = (
        "你是资深技术面试教练。请只依据给定问答做复盘，不编造候选人没说过的事实。"
        "评估要具体、可执行，中文输出。返回严格 JSON。"
    )
    by_id = {q["id"]: q for q in analysis["questions"]}
    overall: dict = {}
    # 分批送审，保证所有问题都经过 AI 复盘，而不是只分析前 20 个。
    for start in range(0, len(analysis["questions"]), 15):
        chunk = analysis["questions"][start : start + 15]
        q_payload = [
            {
                "id": q["id"],
                "question": q["question"][:300],
                "category": q["category"],
                "answer": q["answer_preview"][:1200],
                "metrics": {
                    "duration_sec": q["metrics"]["duration"],
                    "chars": q["metrics"]["units"],
                    "rate_per_min": q["metrics"]["rate"],
                    "filler_rate": q["metrics"]["filler_rate"],
                    "pause_ratio": q["metrics"]["pause_ratio"],
                    "latency_sec": q["metrics"]["latency"],
                },
            }
            for q in chunk
        ]
        user = (
            "下面是面试问答与表达指标。请输出 JSON：\n"
            '{"questions":[{"id":1,"quality":1-5,"summary":"回答要点概述",'
            '"missing_points":["遗漏点"],"better_outline":["改进后的回答提纲"],"followup_risk":"面试官可能追问什么"}],'
            '"overall":{"summary":"整体评价","strengths":["优势"],"weaknesses":["短板"],"plan":["未来 1-2 周行动"]}}\n\n'
            + __import__("json").dumps(q_payload, ensure_ascii=False)
        )
        data = llm.chat_json(system, user)
        for item in data.get("questions", []):
            q = by_id.get(item.get("id"))
            if not q:
                continue
            llm_q = {
                "summary": str(item.get("summary", ""))[:500],
                "missing_points": [str(x)[:200] for x in item.get("missing_points", [])][:6],
                "better_outline": [str(x)[:300] for x in item.get("better_outline", [])][:6],
                "followup_risk": str(item.get("followup_risk", ""))[:300],
            }
            q["llm"] = llm_q
            try:
                ql = float(item.get("quality"))
                if 1 <= ql <= 5:
                    q["quality"] = round(ql * 2) / 2
            except Exception:
                pass
        overall = data.get("overall") or overall
    if overall.get("summary"):
        analysis["summary"] = str(overall["summary"])[:1000]
    for key in ("strengths", "weaknesses", "plan"):
        vals = overall.get(key)
        if isinstance(vals, list) and vals:
            analysis[key] = [str(x)[:300] for x in vals][:8]


def build_cross(sessions: list[dict], llm: LLM | None = None, strict: bool = False) -> dict:
    """sessions: [{meta, analysis}]，按时间正序。"""
    category_counts: Counter = Counter()
    issue_counts: Counter = Counter()
    clusters: list[dict] = []
    total_questions = 0

    for s in sessions:
        analysis = s["analysis"]
        total_questions += len(analysis.get("questions", []))
        for cat, n in analysis.get("categories", {}).items():
            category_counts[cat] += n
        for issue in analysis.get("weaknesses", []):
            issue_counts[issue] += 1
        for q in analysis.get("questions", []):
            text = q["question"]
            key = question_key(text)
            if len(key) < 4:
                continue
            matched = None
            for c in clusters:
                if jaccard(key, c["key"]) >= 0.45:
                    matched = c
                    break
            if matched:
                matched["count"] += 1
                matched["sessions"].add(s["meta"]["id"])
                if q["quality"] is not None:
                    matched["qualities"].append(q["quality"])
            else:
                clusters.append(
                    {
                        "key": key,
                        "representative": text[:120],
                        "category": q["category"],
                        "count": 1,
                        "sessions": {s["meta"]["id"]},
                        "qualities": [q["quality"]] if q["quality"] is not None else [],
                    }
                )

    for c in clusters:
        c["sessions"] = len(c["sessions"])
        c["avg_quality"] = round(sum(c["qualities"]) / len(c["qualities"]), 1) if c["qualities"] else None
        c.pop("qualities", None)
    clusters.sort(key=lambda c: (-c["sessions"], -c["count"]))

    trend = []
    for s in sessions:
        agg = s["analysis"].get("aggregate", {})
        trend.append(
            {
                "id": s["meta"]["id"],
                "date": s["meta"].get("created_at", "")[:10],
                "company": s["meta"].get("company", ""),
                "role": s["meta"].get("role", ""),
                "questions": len(s["analysis"].get("questions", [])),
                "fluency": agg.get("fluency", 0),
                "filler_rate": agg.get("filler_rate", 0),
                "nervous_score": agg.get("nervous_score", 0),
                "talk_ratio": agg.get("talk_ratio", 0),
            }
        )

    cross = {
        "session_count": len(sessions),
        "question_count": total_questions,
        "categories": dict(category_counts.most_common()),
        "recurring_questions": clusters[:15],
        "recurring_weaknesses": [{"issue": k, "count": v} for k, v in issue_counts.most_common(12)],
        "trend": trend,
        "summary": "",
        "systemic_gaps": [],
        "plan": [],
        "llm_used": False,
    }

    if strict and sessions and (not llm or not llm.available):
        raise LLMError("AI 报告模式需要可用的 LLM")
    if llm and llm.available and sessions:
        try:
            payload = {
                "session_count": len(sessions),
                "categories": cross["categories"],
                "recurring_questions": [
                    {"question": c["representative"], "sessions": c["sessions"], "avg_quality": c["avg_quality"]}
                    for c in clusters[:10]
                ],
                "recurring_weaknesses": cross["recurring_weaknesses"][:8],
                "trend": trend,
            }
            system = (
                "你是面试教练。请基于多场面试的聚合数据，找出共性问题，不要编造。"
                "输出严格 JSON，中文。"
            )
            user = (
                '返回 {"summary":"两三句话总结","systemic_gaps":["系统性短板"],"plan":["未来 2-4 周训练计划"]}\n\n'
                + __import__("json").dumps(payload, ensure_ascii=False)
            )
            data = llm.chat_json(system, user)
            cross["summary"] = str(data.get("summary", ""))[:800]
            cross["systemic_gaps"] = [str(x)[:300] for x in data.get("systemic_gaps", [])][:8]
            cross["plan"] = [str(x)[:300] for x in data.get("plan", [])][:8]
            cross["llm_used"] = True
        except LLMError as exc:
            if strict:
                raise
            cross["llm_error"] = str(exc)

    if not cross.get("summary"):
        if strict and sessions:
            raise LLMError("AI 跨场分析没有返回总结")
        _fallback_cross(cross)

    return cross
