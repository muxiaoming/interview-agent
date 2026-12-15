from interview_agent.reports import write_draft_reports
from interview_agent.termfix import apply_terms
from interview_agent.transcript import normalize_segments


def test_apply_terms_fixes_common_asr_terms():
    text = "转Engine的开发，用的是pg sql、Es和GS，文档用Mail.io解析"
    out, stats = apply_terms(text)
    assert "Agent" in out
    assert "PgSQL" in out
    assert "ES" in out
    assert "JS" in out
    assert "MinerU" in out
    assert stats["term_replacements"] >= 5


def test_normalize_segments_counts_term_replacements():
    segs = [{"start": 0, "end": 1, "speaker": "candidate", "text": "我用Engine和pg"}]
    out, stats = normalize_segments(segs)
    assert out[0]["text"] == "我用Agent和PgSQL"
    assert stats["term_replacements"] == 2


def test_draft_reports_are_rule_only_and_have_no_ai_sections(tmp_path):
    segs = [
        {"start": 1, "end": 3, "speaker": "interviewer", "text": "介绍一下项目"},
        {"start": 4, "end": 10, "speaker": "candidate", "text": "我做过 Agent 和 ES"},
    ]
    norm, stats = normalize_segments(segs)
    meta = {"id": "s1", "company": "测试", "created_at": "2026-12-15T20:00:00+08:00"}
    files = write_draft_reports(tmp_path, meta, segs, norm, stats)
    names = {p.name for p in files}
    assert names == {"01_原始转录.md", "02_归一化转录.md"}
    report = (tmp_path / "02_归一化转录.md").read_text(encoding="utf-8")
    assert "尚未调用大模型" in report
    assert "### Q1" in report
    assert not (tmp_path / "03_问题与回答质量.md").exists()
