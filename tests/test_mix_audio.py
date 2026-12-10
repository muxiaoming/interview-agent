from __future__ import annotations

import array
import shutil
import unittest
import uuid
import wave
from pathlib import Path

from interview_agent.mix_audio import mix_tracks


class TestMixAudio(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path("data") / f"test_mix_{uuid.uuid4().hex[:8]}"
        self.root.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _write(self, name: str, channels: int, values: list[int]) -> Path:
        path = self.root / name
        with wave.open(str(path), "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(array.array("h", values).tobytes())
        return path

    def test_mixes_two_tracks_to_mono(self) -> None:
        system = self._write("system.wav", 2, [1000, 1000] * 1600)
        mic = self._write("mic.wav", 1, [2000] * 1600)
        out = self.root / "mixed.wav"
        duration = mix_tracks([system], [mic], out)
        self.assertAlmostEqual(duration, 0.1, places=3)
        with wave.open(str(out), "rb") as w:
            self.assertEqual(w.getnchannels(), 1)
            self.assertEqual(w.getsampwidth(), 2)
            self.assertEqual(w.getframerate(), 16000)
            self.assertEqual(w.getnframes(), 1600)
            data = array.array("h")
            data.frombytes(w.readframes(w.getnframes()))
            self.assertGreater(max(data), 2000)

    def test_requires_both_tracks(self) -> None:
        system = self._write("system.wav", 1, [0] * 10)
        with self.assertRaises(ValueError):
            mix_tracks([system], [], self.root / "mixed.wav")


if __name__ == "__main__":
    unittest.main()
