from interview_agent import hallucination


class FakeLLM:
    def __init__(self, decisions):
        self.decisions = decisions
        self.calls = 0

    def chat_json(self, system, user):
        self.calls += 1
        return {"decisions": self.decisions}


def test_audit_only_drops_explicitly_confirmed_hallucinations():
    segments = [
        {"start": 0, "end": 1, "text": "真实提问", "no_speech_prob": 0.1},
        {"start": 1, "end": 2, "text": "模型幻觉", "no_speech_prob": 0.9, "track": "system"},
        {"start": 2, "end": 3, "text": "真实回答", "avg_logprob": -1.2},
        {"start": 3, "end": 4, "text": "真实收尾", "no_speech_prob": 0.2},
    ]
    llm = FakeLLM([
        {"id": 0, "keep": False, "reason": "静音处固定句"},
        {"id": 1, "keep": True, "reason": "是回答"},
    ])
    kept, dropped, stats = hallucination.audit_segments(segments, llm)

    assert [s["text"] for s in kept] == ["真实提问", "真实回答", "真实收尾"]
    assert [d["text"] for d in dropped] == ["模型幻觉"]
    assert stats == {"audited": 2, "dropped": 1, "batches": 1}
    assert llm.calls == 1


def test_audit_keeps_when_llm_has_no_decision_for_candidate():
    segments = [
        {"start": 0, "end": 1, "text": "可能是真的", "no_speech_prob": 0.9},
    ]
    llm = FakeLLM([])
    kept, dropped, stats = hallucination.audit_segments(segments, llm)
    assert kept == segments
    assert dropped == []
    assert stats["audited"] == 1 and stats["dropped"] == 0


def test_audit_without_confidence_metadata_makes_no_llm_call():
    segments = [{"start": 0, "end": 1, "text": "旧版本转录"}]
    llm = FakeLLM([{"id": 0, "keep": False}])
    kept, dropped, stats = hallucination.audit_segments(segments, llm)
    assert kept == segments
    assert dropped == []
    assert llm.calls == 0


def test_suspicion_reasons_accepts_partial_metadata():
    assert hallucination.suspicion_reasons({"no_speech_prob": 0.61}) == ["no_speech_prob>=0.6"]
    assert hallucination.suspicion_reasons({"temperature": 0.9}) == ["temperature>=0.8"]
    assert hallucination.suspicion_reasons({"text": "无元数据"}) == []
