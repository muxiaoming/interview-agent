from __future__ import annotations

import json
import os
import shutil
import unittest
import uuid
from pathlib import Path
from unittest import mock

from interview_agent.cross import run_cross
from interview_agent.llm import LLMError
from interview_agent.pipeline import ingest
from interview_agent import transcript as transcript_mod

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample" / "transcript_sample.json"
TEST_ROOT = ROOT / "data" / "test"
TEST_ROOT.mkdir(parents=True, exist_ok=True)


class FakeLLM:
    """模拟 LLM：归一化去掉“就是”，分析返回固定结构。"""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.available = enabled

    def describe(self) -> str:
        return "fake-llm"

    def require(self) -> None:
        if not self.available:
            raise RuntimeError("fake llm unavailable")

    def chat_json(self, system: str, user: str) -> dict:
        if "校对" in system:
            payload = json.loads(user.split("\n\n", 1)[1])
            return {
                "segments": [
                    {"id": item["id"], "text": item["text"].replace("就是", "")}
                    for item in payload
                ]
            }
        return {
            "questions": [
                {
                    "id": 1,
                    "quality": 4.5,
                    "summary": "自我介绍结构完整，但缺少量化。",
                    "missing_points": ["项目规模"],
                    "better_outline": ["结论", "两个项目", "结果数字"],
                    "followup_risk": "会追问项目细节",
                }
            ],
            "overall": {
                "summary": "整体表达清楚，深度不足。",
                "strengths": ["表达有条理"],
                "weaknesses": ["缺少数据"],
                "plan": ["补量化结果"],
            },
        }


def _workdir() -> Path:
    d = TEST_ROOT / uuid.uuid4().hex[:8]
    d.mkdir(parents=True, exist_ok=True)
    return d


class TestPipeline(unittest.TestCase):
    def _rules_mode(self):
        return mock.patch.dict(os.environ, {"INTERVIEW_REPORT_MODE": "rules"})

    def test_demo_end_to_end(self) -> None:
        td = _workdir()
        try:
            with self._rules_mode():
                sess = ingest(
                    path=SAMPLE,
                    company="测试公司",
                    role="后端开发",
                    round_="二面",
                    data_dir=td,
                    use_llm=False,
                )
            names = [
                "01_原始转录.md",
                "02_归一化转录.md",
                "03_问题与回答质量.md",
                "04_提升清单.md",
                "05_表达与状态分析.md",
                "06_综合复盘.md",
            ]
            for name in names:
                p = sess.dir / name
                self.assertTrue(p.exists(), name)
                self.assertGreater(p.stat().st_size, 300, name)

            raw = (sess.dir / "01_原始转录.md").read_text(encoding="utf-8")
            norm = (sess.dir / "02_归一化转录.md").read_text(encoding="utf-8")
            raw_body = "\n".join(line for line in raw.splitlines() if line.startswith("**["))
            norm_body = "\n".join(line for line in norm.splitlines() if line.startswith("**["))
            self.assertIn("嗯", raw_body)
            self.assertNotIn("嗯", norm_body)
            self.assertIn("面试官", raw)

            analysis = json.loads((sess.dir / "analysis.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(analysis["questions"]), 10)
            self.assertTrue(any(q["quality"] is not None for q in analysis["questions"]))
            self.assertIn("fluency", analysis["aggregate"])

            metrics = json.loads((sess.dir / "metrics.json").read_text(encoding="utf-8"))
            self.assertGreater(metrics["aggregate"]["talk_ratio"], 0)

            with self._rules_mode():
                cross, path = run_cross(td, use_llm=False)
            self.assertEqual(cross["session_count"], 1)
            self.assertTrue(Path(path).exists())
            self.assertGreaterEqual(len(cross["recurring_questions"]), 1)
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_text_transcript(self) -> None:
        td = _workdir()
        try:
            txt = Path(td) / "chat.txt"
            txt.write_text(
                "[00:00] 面试官：做个自我介绍。\n"
                "[00:02] 我：嗯，好的，我叫张三，做后端三年。\n"
                "[00:20] 面试官：为什么离职？\n"
                "[00:22] 我：嗯，那个，想换个方向。\n",
                encoding="utf-8",
            )
            with self._rules_mode():
                sess = ingest(path=txt, data_dir=td, use_llm=False)
            analysis = json.loads((sess.dir / "analysis.json").read_text(encoding="utf-8"))
            self.assertEqual(len(analysis["questions"]), 2)
            self.assertTrue((sess.dir / "03_问题与回答质量.md").exists())
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_single_track_mobile_speaker_inference(self) -> None:
        """手机单文件 m4a：没有分轨，但应补出面试官/候选人标签。"""
        td = _workdir()
        try:
            audio = td / "phone.m4a"
            audio.write_bytes(b"fake m4a")
            fake = {
                "language": "zh",
                "duration_sec": 3.0,
                "segments": [
                    {"start": 0.0, "end": 1.0, "speaker": "unknown", "text": "请做一下自我介绍？"},
                    {"start": 1.0, "end": 2.0, "speaker": "unknown", "text": "好的，我叫张三。"},
                    {"start": 2.0, "end": 3.0, "speaker": "unknown", "text": "为什么离职？"},
                ],
            }
            with mock.patch("interview_agent.transcribe.transcribe_file", return_value=fake), self._rules_mode():
                sess = ingest(path=audio, data_dir=td, use_llm=False)

            raw = json.loads((sess.dir / "transcript.raw.json").read_text(encoding="utf-8"))
            self.assertEqual([s["speaker"] for s in raw["segments"]], ["interviewer", "candidate", "interviewer"])
            analysis = json.loads((sess.dir / "analysis.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(analysis["questions"]), 1)
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_llm_paths_with_fake(self) -> None:
        td = _workdir()
        try:
            with mock.patch("interview_agent.pipeline.LLM", FakeLLM):
                sess = ingest(path=SAMPLE, data_dir=td, use_llm=True)
            analysis = json.loads((sess.dir / "analysis.json").read_text(encoding="utf-8"))
            self.assertTrue(analysis["llm_used"])
            self.assertEqual(sess.meta["normalization"], "rules+llm")
            self.assertTrue(analysis["questions"][0].get("llm"))
            norm = json.loads((sess.dir / "transcript.normalized.json").read_text(encoding="utf-8"))
            self.assertEqual(norm["normalization"], "rules+llm")
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_ai_mode_requires_llm_instead_of_rule_fallback(self) -> None:
        td = _workdir()
        try:
            with mock.patch.dict(
                os.environ,
                {"INTERVIEW_REPORT_MODE": "ai", "LLM_API_KEY": "", "DEEPSEEK_API_KEY": ""},
            ):
                with self.assertRaises(LLMError):
                    ingest(path=SAMPLE, data_dir=td, use_llm=True)
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_ai_mode_rejects_no_llm_flag(self) -> None:
        td = _workdir()
        try:
            with mock.patch.dict(os.environ, {"INTERVIEW_REPORT_MODE": "ai"}):
                with self.assertRaises(LLMError):
                    ingest(path=SAMPLE, data_dir=td, use_llm=False)
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_ai_correction_prompt_keeps_agent_terms(self) -> None:
        class CaptureLLM:
            def __init__(self):
                self.system = ""

            def chat_json(self, system: str, user: str) -> dict:
                self.system = system
                payload = json.loads(user.split("\n\n", 1)[1])
                return {"segments": [{"id": x["id"], "text": x["text"]} for x in payload]}

        llm = CaptureLLM()
        with mock.patch.dict(os.environ, {"INTERVIEW_GLOSSARY": "ReAct,Plan"}):
            transcript_mod.normalize_segments_llm(
                [{"id": 0, "start": 0.0, "end": 1.0, "speaker": "candidate", "text": "react和plan的区别"}],
                llm,
            )
        self.assertIn("ReAct", llm.system)
        self.assertIn("Plan", llm.system)
        self.assertIn("不要改成 React/Vue", llm.system)


if __name__ == "__main__":
    unittest.main()
