"""Web 控制台冒烟测试：不启动真实录音，只验证页面/状态/权限边界。"""
from __future__ import annotations

import shutil
import os
import unittest
import uuid
import wave
import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from interview_agent import store
from interview_agent.server import _recent, create_app


class TestWebConsole(unittest.TestCase):
    def setUp(self) -> None:
        # 不用 tempfile：DSH 沙箱下 tempfile 目录的 ACL 可能拒绝再建子目录。
        self.root = Path("data") / f"test_web_{uuid.uuid4().hex[:8]}"
        self.root.mkdir(parents=True, exist_ok=True)
        self.client = TestClient(create_app(self.root))

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_index_has_controls(self) -> None:
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        for text in ("开始录音", "停止录音", "设备自检", "最近录音", "面试库", "原始录音"):
            self.assertIn(text, r.text)

    def test_status_shape(self) -> None:
        r = self.client.get("/api/status")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIsNone(data["job"])
        self.assertIn("recent", data)

    def test_docs_is_report_page_not_swagger(self) -> None:
        r = self.client.get("/docs")
        self.assertEqual(r.status_code, 200)
        self.assertIn("报告", r.text)
        self.assertNotIn("Swagger UI", r.text)

    def test_report_doc_is_rendered_html(self) -> None:
        sess = store.create(self.root, company="测试公司", role="后端", round_="一面")
        (sess.dir / "06_综合复盘.md").write_text(
            "# 06 综合复盘\n\n| 项目 | 内容 |\n| --- | --- |\n| 公司 | 测试公司 |\n",
            encoding="utf-8",
        )
        r = self.client.get(f"/session/{sess.id}/doc/06_综合复盘.md")
        self.assertEqual(r.status_code, 200)
        self.assertIn("<h1>06 综合复盘</h1>", r.text)
        self.assertIn("<table>", r.text)
        self.assertIn("测试公司", r.text)
        self.assertIn("下载离线 HTML", r.text)

    def test_raw_markdown_link_redirects_to_rendered_page(self) -> None:
        sess = store.create(self.root, company="测试公司", role="后端", round_="一面")
        (sess.dir / "02_归一化转录.md").write_text("# 02 问答实录\n\n问题", encoding="utf-8")
        raw_url = f"/session/{sess.id}/files/02_归一化转录.md"
        r = self.client.get(raw_url, follow_redirects=False)
        self.assertEqual(r.status_code, 307)
        self.assertIn(f"/session/{sess.id}/doc/", r.headers["location"])
        r = self.client.get(raw_url, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("<h1>02 问答实录</h1>", r.text)
        download = self.client.get(raw_url + "?download=1")
        self.assertEqual(download.status_code, 200)
        self.assertIn("text/markdown", download.headers["content-type"])

    def test_report_index_groups_by_interview(self) -> None:
        sess = store.create(self.root, company="测试公司", role="后端", round_="一面")
        (sess.dir / "02_归一化转录.md").write_text("# 02\n\n问题", encoding="utf-8")
        r = self.client.get("/docs")
        self.assertEqual(r.status_code, 200)
        self.assertIn("测试公司", r.text)
        self.assertIn("02 问答实录", r.text)

    def test_document_edit_and_delete_workflow(self) -> None:
        sess = store.create(self.root, company="测试公司", role="后端", round_="一面")
        segments = [
            {"start": 0, "end": 2, "speaker": "interviewer", "text": "旧问题"},
            {"start": 2, "end": 4, "speaker": "candidate", "text": "旧回答"},
        ]
        (sess.dir / "transcript.corrected.json").write_text(
            json.dumps({"segments": segments}, ensure_ascii=False), encoding="utf-8"
        )
        (sess.dir / "01_原始转录.md").write_text("# 01 原始转录\n\n旧问题", encoding="utf-8")
        (sess.dir / "02_归一化转录.md").write_text("# 02 问答实录\n\n旧问题", encoding="utf-8")
        (sess.dir / "06_综合复盘.md").write_text("# 06 综合复盘\n\n旧报告", encoding="utf-8")

        page = self.client.get(f"/session/{sess.id}/edit/01_原始转录.md")
        self.assertEqual(page.status_code, 200)
        self.assertIn("保存文本", page.text)

        saved = self.client.post(
            f"/session/{sess.id}/edit/01_原始转录.md",
            data={
                "speaker_0": "interviewer", "text_0": "新问题",
                "speaker_1": "candidate", "text_1": "新回答",
            },
            follow_redirects=True,
        )
        self.assertEqual(saved.status_code, 200)
        self.assertIn("新问题", (sess.dir / "02_归一化转录.md").read_text(encoding="utf-8"))
        meta = json.loads((sess.dir / "meta.json").read_text(encoding="utf-8"))
        self.assertTrue(meta.get("reports_stale"))

        deleted = self.client.post(f"/session/{sess.id}/doc/06_综合复盘.md/delete")
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse((sess.dir / "06_综合复盘.md").exists())
        self.assertTrue(list((sess.dir / "archive").glob("trash_*")))

    def test_unregistered_recording_can_be_imported(self) -> None:
        raw = self.root / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        prefix = "20261214_160000"
        for kind in ("system", "mic"):
            path = raw / f"{prefix}.{kind}.000.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(b"\x00\x00" * 1600)
        page = self.client.get("/recordings")
        self.assertEqual(page.status_code, 200)
        self.assertIn("入库并打开", page.text)
        r = self.client.post(f"/recordings/{prefix}/import")
        self.assertEqual(r.status_code, 200)
        self.assertIn(prefix, r.text)
        review = "面试官水平不错，但我应该是无了"
        edited = self.client.post(
            f"/interviews/{prefix}/edit",
            data={"self_review": review},
        )
        self.assertEqual(edited.status_code, 200)
        self.assertIn(review, edited.text)
        self.assertIn(review, self.client.get("/sessions").text)
        again = self.client.post(f"/recordings/{prefix}/import")
        self.assertEqual(again.status_code, 200)

    def test_record_start_requires_consent(self) -> None:
        r = self.client.post("/api/record/start", data={})
        self.assertEqual(r.status_code, 400)

    def test_analyze_requires_ai_key(self) -> None:
        with patch.dict(
            os.environ,
            {"INTERVIEW_REPORT_MODE": "ai", "LLM_API_KEY": "", "DEEPSEEK_API_KEY": ""},
        ):
            r = self.client.post("/interviews/not-found/analyze")
        self.assertEqual(r.status_code, 400)
        self.assertIn("LLM_API_KEY", r.text)

    def test_stop_without_recording(self) -> None:
        r = self.client.post("/api/record/stop")
        self.assertEqual(r.status_code, 409)

    def test_verify_rejects_traversal(self) -> None:
        r = self.client.post("/api/verify", data={"prefix": "../outside"})
        self.assertEqual(r.status_code, 400)

    def test_recent_recording_has_playable_tracks(self) -> None:
        raw = self.root / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        prefix = "20261210_200000"
        for kind in ("system", "mic"):
            path = raw / f"{prefix}.{kind}.000.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(b"\x00\x00" * 1600)
        r = self.client.get("/api/status")
        self.assertEqual(r.status_code, 200)
        rows = r.json()["recent"]
        self.assertTrue(rows)
        self.assertEqual(rows[0]["name"], prefix)
        self.assertEqual(len(rows[0]["tracks"]), 2)
        url = rows[0]["tracks"][0]["files"][0]["url"]
        self.assertTrue(url.startswith("/media/raw/"))
        media = self.client.get(url)
        self.assertEqual(media.status_code, 200)
        self.assertTrue(media.headers["content-type"].startswith("audio/"))

    def test_recent_single_track_reports_missing_system(self) -> None:
        raw = self.root / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        prefix = "20261210_200004"
        path = raw / f"{prefix}.mic.000.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\x00\x00" * 1600)
        rows = self.client.get("/api/status").json()["recent"]
        self.assertEqual(rows[0]["name"], prefix)
        self.assertIn("没有捕获到对方声音", rows[0]["warning"])

    def test_recent_can_hide_live_prefix(self) -> None:
        raw = self.root / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        prefix = "20261210_200001"
        for kind in ("system", "mic"):
            path = raw / f"{prefix}.{kind}.000.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(b"\x00\x00" * 1600)
        self.assertEqual(_recent(self.root, exclude=prefix), [])

    def test_analyze_rejects_missing_tracks(self) -> None:
        with patch.dict(os.environ, {"INTERVIEW_REPORT_MODE": "rules"}):
            r = self.client.post("/api/record/analyze", data={"prefix": "20261210_200002"})
        self.assertEqual(r.status_code, 400)

    def test_analyze_queues_mixed_track(self) -> None:
        raw = self.root / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        prefix = "20261210_200003"
        for kind in ("system", "mic"):
            path = raw / f"{prefix}.{kind}.000.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(b"\x00\x00" * 1600)
        with patch.dict(os.environ, {"INTERVIEW_REPORT_MODE": "rules"}):
            with patch("interview_agent.server.JOB_Q.put") as put:
                r = self.client.post("/api/record/analyze", data={"prefix": prefix})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["sid"])
        self.assertTrue(put.called)

    def test_raw_media_rejects_non_audio(self) -> None:
        raw = self.root / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        (raw / "notes.txt").write_text("x", encoding="utf-8")
        r = self.client.get("/media/raw/notes.txt")
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
