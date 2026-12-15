from __future__ import annotations

import sys
import types
import unittest
from unittest import mock

from interview_agent import transcribe, transcript


class _Word:
    def __init__(self, start: float, end: float):
        self.start = start
        self.end = end


class _Segment:
    def __init__(self, start: float, end: float, text: str, words):
        self.start = start
        self.end = end
        self.text = text
        self.words = words


class _Info:
    language = "zh"
    duration = 30.0


class _FakeModel:
    captured: dict = {}

    def __init__(self, source, device, compute_type):
        type(self).captured["source"] = source
        type(self).captured["device"] = device
        type(self).captured["compute_type"] = compute_type

    def transcribe(self, path, **kwargs):
        type(self).captured["kwargs"] = kwargs
        seg = _Segment(
            52.0,
            221.0,
            "在这个项目里面",
            [_Word(219.71, 220.2), _Word(220.2, 220.89)],
        )
        return iter([seg]), _Info()


class TestTranscribe(unittest.TestCase):
    def test_word_timestamps_trim_long_segment(self) -> None:
        self.assertEqual(
            transcribe._segment_bounds(
                _Segment(52.0, 221.0, "在这个项目里面", [_Word(219.71, 220.2), _Word(220.2, 220.89)]),
                [_Word(219.71, 220.2), _Word(220.2, 220.89)],
            ),
            (219.71, 220.89),
        )

    def test_transcribe_requests_word_timestamps(self) -> None:
        fake = types.SimpleNamespace(WhisperModel=_FakeModel)
        _FakeModel.captured.clear()
        with mock.patch.dict(sys.modules, {"faster_whisper": fake}):
            result = transcribe.transcribe_file(
                "fake.wav", model_size="small", device="cpu", compute_type="int8"
            )
        self.assertTrue(_FakeModel.captured["kwargs"]["word_timestamps"])
        segment = result["segments"][0]
        self.assertEqual((segment["start"], segment["end"]), (219.71, 220.89))
        self.assertEqual(result["device"], "cpu")

    def test_mic_interviewer_echo_is_removed(self) -> None:
        system = [
            {"start": 213.7, "end": 222.2, "text": "项目里原来你主要负责什么东西"},
            {"start": 755.3, "end": 760.0, "text": "那Redis在这里边起了什么作用"},
            {"start": 1300.3, "end": 1301.2, "text": "算法策略啊"},
            {"start": 1301.2, "end": 1302.5, "text": "服务架构的优化啊"},
        ]
        mic = [
            {"start": 213.7, "end": 222.2, "text": "项目里原来你主要负责什么东西"},
            {"start": 755.3, "end": 758.3, "text": "那Redis在这里边"},
            {"start": 758.3, "end": 760.0, "text": "起了什么作用"},
            {"start": 760.0, "end": 762.0, "text": "它是做缓存的"},
            {"start": 1300.0, "end": 1302.2, "text": "算法策略服务架构的优化"},
            {"start": 1318.2, "end": 1330.6, "text": "了解了"},
        ]
        kept, removed = transcript.dedupe_mic_echoes(system, mic)
        self.assertEqual(len(removed), 4)
        self.assertEqual([s["text"] for s in kept], ["它是做缓存的", "了解了"])

    def test_early_mic_echo_before_interviewer_turn(self) -> None:
        system = [{"start": 6.6, "end": 8.0, "text": "可以先自我介绍一下"}]
        mic = [{"start": 3.0, "end": 7.7, "text": "可以先做介绍"}]
        kept, removed = transcript.dedupe_mic_echoes(system, mic)
        self.assertEqual(removed, mic)
        self.assertEqual(kept, [])

    def test_merge_tracks_keeps_short_reply(self) -> None:
        system = [{"start": 10.0, "end": 12.0, "text": "你用过Redis吗？"}]
        mic = [
            {"start": 10.0, "end": 12.0, "text": "你用过Redis吗"},
            {"start": 12.0, "end": 12.5, "text": "对"},
        ]
        stats: dict = {}
        merged = transcript.merge_tracks(system, mic, stats=stats)
        self.assertEqual(stats["mic_echoes_removed"], 1)
        self.assertEqual([s["text"] for s in merged], ["你用过Redis吗？", "对"])
        self.assertEqual([s["speaker"] for s in merged], ["interviewer", "candidate"])


if __name__ == "__main__":
    unittest.main()
