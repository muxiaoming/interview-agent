from __future__ import annotations

from fastapi.testclient import TestClient

from interview_agent import glossary, llm as llm_module, profile, transcript
from interview_agent import server as server_module
from interview_agent.server import create_app


def test_memory_profile_save_and_term_review(tmp_path) -> None:
    client = TestClient(create_app(tmp_path))
    page = client.get("/memory")
    assert page.status_code == 200
    assert "记忆与术语" in page.text

    saved = client.post(
        "/memory",
        data={
            "role_focus": "AI Agent",
            "stacks": "Java, Spring\nMySQL",
            "projects": "知识库、RAG",
            "terms": "PgSQL, Elasticsearch, ReAct, Plan",
            "blocked": "Go, Plan",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    prof = profile.load(tmp_path)
    assert prof["role_focus"] == "AI Agent"
    assert prof["stacks"] == ["Java", "Spring", "MySQL"]
    assert "PgSQL" in prof["terms"]

    added = client.post(
        "/memory/terms/add",
        data={"wrong": "测试错别词", "right": "测试正确词"},
        follow_redirects=False,
    )
    assert added.status_code == 303
    entries = glossary.entries(tmp_path)
    item = next(e for e in entries if e["wrong"] == "测试错别词")
    assert item["status"] == "trusted"

    blocked = client.post(
        "/memory/terms/block",
        data={"wrong": "测试错别词"},
        follow_redirects=False,
    )
    assert blocked.status_code == 303
    assert next(e for e in glossary.entries(tmp_path) if e["wrong"] == "测试错别词")["status"] == "blocked"
    assert "测试错别词" not in glossary.terms(tmp_path)

    deleted = client.post(
        "/memory/terms/delete",
        data={"wrong": "测试错别词"},
        follow_redirects=False,
    )
    assert deleted.status_code == 303
    assert all(e["wrong"] != "测试错别词" for e in glossary.entries(tmp_path))


def test_memory_rejects_single_char_term(tmp_path) -> None:
    client = TestClient(create_app(tmp_path))
    response = client.post(
        "/memory/terms/add",
        data={"wrong": "错", "right": "对"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "error=" in response.headers["location"]
    assert glossary.entries(tmp_path) == []


def test_memory_extract_prefills_without_saving(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        profile,
        "extract_from_text",
        lambda text: profile.normalize(
            {"role_focus": "AI Agent", "stacks": ["Java", "PgSQL"], "projects": ["知识库"]}
        ),
    )
    client = TestClient(create_app(tmp_path))
    response = client.post("/memory/extract", data={"text": "我是做 AI Agent 开发的，用 Java 和 PgSQL，做过知识库。"})
    assert response.status_code == 200
    assert "AI 已提取背景草稿" in response.text
    assert 'value="AI Agent"' in response.text
    assert "知识库" in response.text
    assert profile.load(tmp_path)["role_focus"] == ""


def test_memory_voice_transcribes_then_extracts(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        server_module,
        "transcribe_file",
        lambda path: {"segments": [{"text": "我是做 AI Agent 开发的，主要用 Java。"}]},
    )
    monkeypatch.setattr(
        profile,
        "extract_from_text",
        lambda text: profile.normalize({"role_focus": "AI Agent", "stacks": ["Java"]}),
    )
    client = TestClient(create_app(tmp_path))
    response = client.post(
        "/memory/voice",
        files={"audio": ("intro.m4a", b"fake-audio", "audio/mp4")},
    )
    assert response.status_code == 200
    assert "语音已由本地 large-v3 转成文字" in response.text
    assert 'value="AI Agent"' in response.text
    assert not list((tmp_path / "tmp").glob("*"))


class _FakeLLM:
    model = "fake"

    def __init__(self) -> None:
        self.calls = 0

    def chat_json(self, system: str, user: str) -> dict:
        self.calls += 1
        return {
            "segments": [{"id": 0, "text": "我们用 Agent 和 PgSQL"}, {"id": 1, "text": "没问题"}],
            "terms": [{"wrong": "Aging", "right": "Agent"}],
        }


def test_correction_cache_avoids_second_call() -> None:
    llm = _FakeLLM()
    segments = [{"text": "我们用 Aging 和 PG Circle"}, {"text": "没问题"}]
    cache: dict = {}
    first, stats1 = transcript.correct_segments_llm(segments, llm, cache=cache)
    second, stats2 = transcript.correct_segments_llm(segments, llm, cache=cache)
    assert llm.calls == 1
    assert stats1["llm_batches"] == 1
    assert stats1["cache_hits"] == 0
    assert stats2["llm_batches"] == 0
    assert stats2["cache_hits"] == 1
    assert first == second


def test_llm_usage_is_accumulated(monkeypatch) -> None:
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"choices":[{"message":{"content":"ok"}}],"usage":{"prompt_tokens":11,"completion_tokens":7,"total_tokens":18}}'

    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setattr(llm_module.urllib.request, "urlopen", lambda *a, **k: _Resp())
    client = llm_module.LLM()
    assert client.chat("s", "u") == "ok"
    assert client.usage["requests"] == 1
    assert client.usage["prompt_tokens"] == 11
    assert client.usage["completion_tokens"] == 7
    assert client.usage["total_tokens"] == 18
