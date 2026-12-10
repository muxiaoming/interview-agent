"""Web 控制台冒烟测试：不启动真实录音，只验证页面/状态/权限边界。"""
from __future__ import annotations

import shutil
import unittest
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from interview_agent.server import create_app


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
        for text in ("开始录音", "停止录音", "设备自检", "最近录音"):
            self.assertIn(text, r.text)

    def test_status_shape(self) -> None:
        r = self.client.get("/api/status")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIsNone(data["job"])
        self.assertIn("recent", data)

    def test_record_start_requires_consent(self) -> None:
        r = self.client.post("/api/record/start", data={})
        self.assertEqual(r.status_code, 400)

    def test_stop_without_recording(self) -> None:
        r = self.client.post("/api/record/stop")
        self.assertEqual(r.status_code, 409)

    def test_verify_rejects_traversal(self) -> None:
        r = self.client.post("/api/verify", data={"prefix": "../outside"})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
