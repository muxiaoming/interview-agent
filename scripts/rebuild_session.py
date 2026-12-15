"""用已有转写重建一场面试的分析和报告，不重新跑语音识别。"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from interview_agent import analyze, config, reports, store
from interview_agent.llm import LLM


def _norm_stats_from_report(path: Path) -> dict:
    stats = {
        "units_before": 0,
        "units_after": 0,
        "filler_chars_removed": 0,
        "discourse_fillers_removed": 0,
        "repeated_phrases_collapsed": 0,
        "stutter_collapsed": 0,
        "llm_changed": 0,
    }
    if not path.exists():
        return stats
    text = path.read_text(encoding="utf-8")
    fields = {
        "units_before": r"清洗前字数[^：]*：(\d+)",
        "units_after": r"清洗后字数：(\d+)",
        "filler_chars_removed": r"删除语气词：(\d+)",
        "discourse_fillers_removed": r"删除口头禅[^：]*：(\d+)",
        "repeated_phrases_collapsed": r"合并重复短语：(\d+)",
        "stutter_collapsed": r"合并结巴重复：(\d+)",
        "llm_changed": r"AI 校正：(\d+) 段",
    }
    for key, pattern in fields.items():
        match = re.search(pattern, text)
        if match:
            stats[key] = int(match.group(1))
    return stats


def rebuild(session_id: str, data_dir: str = "data") -> None:
    sess = store.load(data_dir, session_id)
    raw = json.loads(sess.path("transcript.raw.json").read_text(encoding="utf-8"))
    norm = json.loads(sess.path("transcript.normalized.json").read_text(encoding="utf-8"))
    stats = _norm_stats_from_report(sess.path("02_归一化转录.md"))

    mode = config.report_mode()
    if mode != "ai":
        raise RuntimeError("当前不是 AI 报告模式；设置 INTERVIEW_REPORT_MODE=ai 后再运行")
    llm = LLM(enabled=True)
    llm.require()

    analysis, agg = analyze.build_analysis(
        sess.id,
        raw["segments"],
        norm["segments"],
        llm=llm,
        strict=True,
    )
    analysis["llm_used"] = bool(analysis.get("llm_used"))
    (sess.path("analysis.json")).write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (sess.path("metrics.json")).write_text(
        json.dumps(
            {
                "aggregate": agg,
                "answers": [{"id": q["id"], "metrics": q["metrics"]} for q in analysis["questions"]],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    sess.meta["llm_used"] = analysis["llm_used"]
    sess.meta["normalization"] = norm.get("normalization", "rules+llm")
    sess.meta["report_mode"] = mode
    store.save_meta(sess)

    files = reports.write_session_reports(
        sess.dir,
        sess.meta,
        raw["segments"],
        norm["segments"],
        stats,
        analysis,
        agg,
    )
    print(f"rebuilt {sess.id}: {len(analysis.get('qa', []))} QA, {len(analysis.get('questions', []))} questions, {len(files)} reports")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session_id")
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args()
    rebuild(args.session_id, args.data_dir)


if __name__ == "__main__":
    main()
