"""01/02 双向同步、录音删除和派生报告删除的回归测试。"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from interview_agent import docmgr, store
from interview_agent.server import create_app

ROOT = Path(__file__).resolve().parent.parent


def _session() -> tuple[Path, str]:
    root = ROOT / "data" / "test" / f"doc_{uuid.uuid4().hex[:8]}"
    root.mkdir(parents=True, exist_ok=True)
    sess = store.create(root, company="测试", source_name="test.wav")
    segments = [
        {"start": 0.0, "end": 1.0, "speaker": "interviewer", "text": "原问题"},
        {"start": 1.0, "end": 2.0, "speaker": "candidate", "text": "原回答"},
    ]
    for name in ("transcript.corrected.json", "transcript.normalized.json"):
        sess.path(name).write_text(
            json.dumps({"segments": segments, "language": "zh", "duration_sec": 2.0}, ensure_ascii=False),
            encoding="utf-8",
        )
    return root, sess.id


def test_edit_01_syncs_02_and_invalidates_reports() -> None:
    root, sid = _session()
    sess = store.load(root, sid)
    (sess.dir / "03_问题与回答质量.md").write_text("旧报告", encoding="utf-8")
    edits = [
        {"text": "改了问题", "speaker": "interviewer"},
        {"text": "改了回答", "speaker": "candidate"},
    ]
    info = docmgr.save_segments(root, sid, "01_原始转录.md", edits)
    norm = json.loads((sess.dir / "transcript.normalized.json").read_text(encoding="utf-8"))
    assert [s["text"] for s in norm["segments"]] == ["改了问题", "改了回答"]
    assert info["changed"] == 2
    meta = store.load(root, sid).meta
    assert meta["reports_stale"] is True
    assert meta["pending_review"] is True


def test_edit_02_syncs_01() -> None:
    root, sid = _session()
    edits = [
        {"text": "问题", "speaker": "interviewer"},
        {"text": "回答", "speaker": "candidate"},
    ]
    docmgr.save_segments(root, sid, "02_归一化转录.md", edits)
    corr = json.loads(
        (root / "sessions" / sid / "transcript.corrected.json").read_text(encoding="utf-8")
    )
    assert [s["text"] for s in corr["segments"]] == ["问题", "回答"]


def test_delete_doc_only_allows_derived_reports() -> None:
    root, sid = _session()
    sess = store.load(root, sid)
    (sess.dir / "03_问题与回答质量.md").write_text("报告", encoding="utf-8")
    with pytest.raises(ValueError):
        docmgr.delete_doc(root, sid, "01_原始转录.md")
    info = docmgr.delete_doc(root, sid, "03_问题与回答质量.md")
    assert not (sess.dir / "03_问题与回答质量.md").exists()
    assert info


def test_delete_recording_requires_exact_name() -> None:
    root = ROOT / "data" / "test" / f"rec_{uuid.uuid4().hex[:8]}"
    (root / "raw").mkdir(parents=True, exist_ok=True)
    (root / "raw" / "20200101_000000.json").write_text("{}", encoding="utf-8")
    (root / "raw" / "20200101_000000.mic.000.wav").write_bytes(b"x")
    with pytest.raises(ValueError):
        docmgr.delete_recording(root, "20200101_000000", "wrong")
    info = docmgr.delete_recording(root, "20200101_000000", "20200101_000000")
    assert info["files"] == 2
    assert not list((root / "raw").glob("20200101_000000.*"))


def test_recording_delete_page_requires_second_confirmation() -> None:
    root = ROOT / "data" / "test" / f"rec_ui_{uuid.uuid4().hex[:8]}"
    (root / "raw").mkdir(parents=True, exist_ok=True)
    (root / "raw" / "20200101_000001.json").write_text("{}", encoding="utf-8")
    client = TestClient(create_app(root))
    page = client.get("/recordings/20200101_000001/delete")
    assert page.status_code == 200
    assert "确认" in page.text
    wrong = client.post(
        "/recordings/20200101_000001/delete", data={"confirm_name": "wrong"}
    )
    assert wrong.status_code == 200
    assert (root / "raw" / "20200101_000001.json").exists()
    ok = client.post(
        "/recordings/20200101_000001/delete",
        data={"confirm_name": "20200101_000001"},
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert not (root / "raw" / "20200101_000001.json").exists()


def test_changes_page_shows_ai_diff() -> None:
    root, sid = _session()
    sess = store.load(root, sid)
    sess.meta["correction_change_count"] = 1
    store.save_meta(sess)
    sess.path("correction_changes.json").write_text(
        json.dumps(
            {
                "created_at": "2026-12-17T12:00:00+08:00",
                "count": 1,
                "changes": [
                    {
                        "index": 0,
                        "start": 0.0,
                        "speaker": "candidate",
                        "before": "我转 Engine",
                        "after": "我转 Agent",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    page = TestClient(create_app(root)).get(f"/session/{sid}/changes")
    assert page.status_code == 200
    assert "我转" in page.text
    assert "<ins>" in page.text
