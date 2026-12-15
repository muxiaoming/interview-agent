"""跨场聚合：高频问题、反复出现的短板、流利度趋势。"""
from __future__ import annotations

import json
from pathlib import Path

from . import analyze, config, reports, store
from .llm import LLM, LLMError


def run_cross(data_dir: str | Path | None = None, use_llm: bool = True) -> tuple[dict, Path]:
    mode = config.report_mode()
    if mode == "ai" and not use_llm:
        raise LLMError("当前是 AI 报告模式，不能使用 --no-llm；如只需规则调试，请设置 INTERVIEW_REPORT_MODE=rules")
    strict = mode == "ai"
    llm = LLM(enabled=True) if strict else LLM(enabled=False)
    if strict:
        llm.require()

    sessions = []
    for s in store.list_sessions(data_dir):
        if not s.done:
            continue
        p = s.path("analysis.json")
        if not p.exists():
            continue
        try:
            analysis = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        sessions.append({"meta": s.meta, "analysis": analysis})
    sessions.sort(key=lambda x: x["meta"].get("created_at", ""))

    cross = analyze.build_cross(sessions, llm, strict=strict)
    out_dir = config.cross_dir(data_dir)
    (out_dir / "cross.json").write_text(json.dumps(cross, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = out_dir / "跨场共性分析.md"
    md_path.write_text(reports.render_cross(cross, sessions), encoding="utf-8")
    return cross, md_path
