from interview_agent.reports import write_draft_reports
from interview_agent.termfix import apply_terms
from interview_agent.transcript import correct_segments_llm, normalize_segments, remove_hallucinations


def test_apply_terms_fixes_common_asr_terms():
    text = "转Engine的开发，用的是pg sql、Es和GS，文档用Mail.io解析"
    out, stats = apply_terms(text)
    assert "Agent" in out
    assert "PgSQL" in out
    assert "ES" in out
    assert "JS" in out
    assert "MinerU" in out
    assert stats["term_replacements"] >= 5


def test_apply_terms_fixes_interview_specific_mishearings():
    text = "PGCircle，RAG 的付款和复块，取纸块，项链检索，Engine 和 lag，NASA GS，技术战"
    out, stats = apply_terms(text)
    assert "PgSQL" in out
    assert "父块" in out
    assert "子块" in out
    assert "向量" in out
    assert "Agent" in out
    assert "RAG" in out
    assert "NestJS" in out
    assert "技术栈" in out
    assert "付款" not in out and "复块" not in out and "纸块" not in out
    assert stats["term_replacements"] >= 9


def test_hallucination_filter_strips_embedded_and_standalone_lines_but_keeps_real_like():
    segs = [
        {"start": 1, "end": 2, "speaker": "candidate", "text": "请不吝点赞 订阅 转发 打赏支持明镜与点点栏目"},
        {
            "start": 3,
            "end": 4,
            "speaker": "interviewer",
            "text": "这样吧 请不吝点赞 订阅 转发 打赏支持明镜与点点栏目 你选一个项目",
        },
        {"start": 5, "end": 6, "speaker": "interviewer", "text": "我最近更新的文档有多少人点赞，你能回答吗"},
    ]
    out, removed = remove_hallucinations(segs)
    assert len(removed) == 2
    assert [s["start"] for s in out] == [3, 5]
    assert "请不吝点赞" not in out[0]["text"]
    assert "你选一个项目" in out[0]["text"]
    assert "点赞" in out[1]["text"]


def test_correct_segments_llm_fixes_terms_without_removing_sentences():
    class FakeLLM:
        def __init__(self):
            self.calls = 0

        def chat_json(self, system, user):
            import json

            self.calls += 1
            assert "不要删除" in system
            payload = json.loads(user.split("\n\n", 1)[1])
            return {
                "segments": [
                    {"id": item["id"], "text": item["text"].replace("PGCircle", "PgSQL").replace("付款", "父块")}
                    for item in payload
                ]
            }

    segs = [
        {"start": 1, "end": 2, "speaker": "candidate", "text": "PGCircle 和付款"},
        {"start": 3, "end": 4, "speaker": "candidate", "text": "这句话没有术语错误"},
    ]
    llm = FakeLLM()
    out, stats = correct_segments_llm(segs, llm)
    assert out[0]["text"] == "PgSQL 和父块"
    assert out[1]["text"] == "这句话没有术语错误"
    assert stats["llm_changed"] == 1
    assert llm.calls == 1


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
