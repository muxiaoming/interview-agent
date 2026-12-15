from __future__ import annotations

import json
import os
import shutil
import unittest
import uuid
import wave
from pathlib import Path
from unittest import mock

from interview_agent.split_audio import split_single_track

ROOT = Path(__file__).resolve().parent.parent
TEST_ROOT = ROOT / "data" / "test"
TEST_ROOT.mkdir(parents=True, exist_ok=True)


def _workdir() -> Path:
    d = TEST_ROOT / uuid.uuid4().hex[:8]
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_wav(path: Path, seconds: float, rate: int = 16000, value: int = 3000) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(value.to_bytes(2, "little", signed=True) * int(rate * seconds))


def _read_wav(path: Path) -> tuple[list[int], int]:
    with wave.open(str(path), "rb") as w:
        rate = w.getframerate()
        frames = w.readframes(w.getnframes())
    import array

    return list(array.array("h", frames)), rate


class TestSplitAudio(unittest.TestCase):
    def test_split_gates_speakers_and_duplicates_overlap(self) -> None:
        d = _workdir()
        try:
            src = d / "phone.wav"
            _write_wav(src, 3.5)
            out = d / "audio"
            info = split_single_track(
                src,
                [
                    {"start": 0.0, "end": 0.8, "speaker": "interviewer", "text": "请自我介绍"},
                    {"start": 0.8, "end": 1.6, "speaker": "candidate", "text": "好的"},
                    {"start": 1.6, "end": 2.4, "speaker": "interviewer", "text": "为什么离职"},
                    {"start": 2.3, "end": 3.0, "speaker": "candidate", "text": "想换个方向"},
                ],
                out,
            )
            self.assertEqual(info["policy"], "duplicate_overlap")
            self.assertGreaterEqual(info["overlap_count"], 1)
            for name in ("system.wav", "mic.wav", "mixed.wav"):
                self.assertTrue((out / name).exists(), name)
            self.assertTrue((out / "speakers.json").exists())

            system, rate = _read_wav(out / "system.wav")
            mic, _ = _read_wav(out / "mic.wav")
            mixed, _ = _read_wav(out / "mixed.wav")
            self.assertEqual(rate, 16000)
            self.assertEqual(len(system), 56000)
            self.assertEqual(len(mic), 56000)
            self.assertEqual(len(mixed), 56000)

            # 面试官段：system 有声音，mic 静音。
            self.assertNotEqual(system[100], 0)
            self.assertEqual(mic[100], 0)
            # 候选人段：mic 有声音，system 静音。
            self.assertEqual(system[16000], 0)
            self.assertNotEqual(mic[16000], 0)
            # 重叠段（2.3-2.4s）：两边都保留，符合 policy=duplicate_overlap。
            self.assertNotEqual(system[38000], 0)
            self.assertNotEqual(mic[38000], 0)
            # 未覆盖的尾部保持静音。
            self.assertEqual(system[-100], 0)
            self.assertEqual(mic[-100], 0)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_split_requires_segments(self) -> None:
        d = _workdir()
        try:
            src = d / "phone.wav"
            _write_wav(src, 1.0)
            with self.assertRaises(ValueError):
                split_single_track(src, [], d / "audio")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_pipeline_split_writes_audio(self) -> None:
        from unittest import mock

        from interview_agent.pipeline import ingest

        d = _workdir()
        try:
            src = d / "phone.wav"
            _write_wav(src, 2.0)
            fake = {
                "language": "zh",
                "duration_sec": 2.0,
                "segments": [
                    {"start": 0.0, "end": 0.8, "speaker": "unknown", "text": "请做一下自我介绍？"},
                    {"start": 0.8, "end": 2.0, "speaker": "unknown", "text": "好的，我叫张三。"},
                ],
            }
            with mock.patch("interview_agent.transcribe.transcribe_file", return_value=fake), mock.patch.dict(
                os.environ, {"INTERVIEW_REPORT_MODE": "rules"}
            ):
                sess = ingest(path=src, data_dir=d / "data", use_llm=False, split_audio=True)
            self.assertTrue((sess.dir / "audio" / "system.wav").exists())
            self.assertTrue((sess.dir / "audio" / "mic.wav").exists())
            self.assertTrue((sess.dir / "speakers.json").exists())
            run = json.loads((sess.dir / "run.json").read_text(encoding="utf-8"))
            self.assertIn("split_audio", run)
            self.assertEqual(run["split_audio"]["policy"], "duplicate_overlap")
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
