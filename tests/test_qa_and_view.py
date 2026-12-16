"""问答分组、报告文本和 Markdown 渲染的回归测试。"""
from __future__ import annotations

from interview_agent.analyze import pair_qa
from interview_agent.markdown_view import render_markdown, render_standalone_html


def _seg(speaker: str, start: float, end: float, text: str) -> dict:
    return {"speaker": speaker, "start": start, "end": end, "text": text}


def test_short_candidate_ack_does_not_split_question() -> None:
    segs = [
        _seg("interviewer", 0, 2, "可以介绍一下项目吗？"),
        _seg("candidate", 2, 2.5, "嗯"),
        _seg("candidate", 2.5, 3, "好的"),
        _seg("interviewer", 3, 5, "背景是什么？"),
        _seg("candidate", 5, 20, "背景是内部文档非常杂乱，我们做了统一解析。"),
        _seg("interviewer", 20, 22, "那你有问题吗？"),
    ]

    pairs = pair_qa(segs)

    assert len(pairs) == 1
    assert "介绍一下项目" in pairs[0]["question"]
    assert "背景是什么" in pairs[0]["question"]
    assert "统一解析" in pairs[0]["answer"]
    assert "嗯" not in pairs[0]["answer"]


def test_device_check_is_not_a_question() -> None:
    segs = [
        _seg("interviewer", 0, 2, "能听见吗？"),
        _seg("candidate", 2, 3, "能听见。"),
        _seg("interviewer", 3, 5, "为什么想做后端？"),
        _seg("candidate", 5, 15, "因为我喜欢做系统设计和性能优化。"),
    ]
    pairs = pair_qa(segs)
    assert len(pairs) == 1
    assert "为什么想做后端" in pairs[0]["question"]


def test_device_chatter_does_not_drop_self_introduction() -> None:
    segs = [
        _seg("interviewer", 0, 2, "我这摄像头有点问题，"),
        _seg("interviewer", 2, 4, "还是请你先做一下自我介绍好吧。"),
        _seg("candidate", 4, 20, "好，我叫周子齐，我有四年开发经验。"),
    ]
    pairs = pair_qa(segs)
    assert len(pairs) == 1
    assert "自我介绍" in pairs[0]["question"]
    assert "摄像头" not in pairs[0]["question"]
    assert "周子齐" in pairs[0]["answer"]


def test_qa_join_uses_commas_instead_of_cjk_spaces() -> None:
    segs = [
        _seg("interviewer", 0, 4, "这种情况怎么处理"),
        _seg("interviewer", 4, 8, "重试还是降级"),
        _seg("candidate", 8, 20, "这种就是超时的话 就是要搭配这个重试"),
        _seg("candidate", 20, 30, "重试然后指数退避"),
    ]
    pairs = pair_qa(segs)
    assert len(pairs) == 1
    assert "这种情况怎么处理，重试还是降级？" == pairs[0]["question"]
    assert "这种就是超时的话就是要搭配这个重试，重试然后指数退避。" == pairs[0]["answer"]


def test_markdown_is_rendered_and_sanitized() -> None:
    html = render_markdown("# 标题\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\n<script>alert(1)</script>")
    assert "<h1>标题</h1>" in html
    assert "<table>" in html
    assert "<script>" not in html


def test_standalone_html_report_is_complete_and_styled() -> None:
    html = render_standalone_html("06 综合复盘", "测试公司 · 后端", "<h1>正文</h1>")
    assert html.startswith("<!doctype html>")
    assert "<style>" in html
    assert "<title>06 综合复盘</title>" in html
    assert "<h1>正文</h1>" in html
    assert "打印 / 另存为 PDF" in html


def test_report_renders_qa_turns_not_each_segment() -> None:
    from interview_agent import reports

    analysis = {
        "qa": [
            {
                "id": 1,
                "start": 10,
                "end": 20,
                "question": "介绍一下项目。",
                "answer": "我们做了一个统一解析服务。",
            }
        ],
        "questions": [],
    }
    text = reports.render_normalized(
        {"id": "x", "company": "测试公司", "role": "后端", "round": "一面", "created_at": "2026-01-01"},
        [{"speaker": "interviewer", "text": "旧格式"}],
        {},
        analysis,
    )
    assert "### Q1" in text
    assert "**面试官**：介绍一下项目。" in text
    assert "**我**：我们做了一个统一解析服务。" in text
