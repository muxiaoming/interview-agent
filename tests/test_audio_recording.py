from __future__ import annotations

import json
import shutil
import threading
import time
import unittest
import uuid
import wave
from pathlib import Path
from unittest import mock

from interview_agent import audio_devices as ad
from interview_agent.recorder import SegmentedWavWriter, record, verify

ROOT = Path(__file__).resolve().parent.parent
TEST_ROOT = ROOT / "data" / "test"
TEST_ROOT.mkdir(parents=True, exist_ok=True)


def _workdir() -> Path:
    d = TEST_ROOT / uuid.uuid4().hex[:8]
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_wav(path: Path, seconds: float, value: int, rate: int = 16000) -> None:
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(value.to_bytes(2, "little", signed=True) * frames)


class TestAudioDevices(unittest.TestCase):
    def test_classify_profiles(self) -> None:
        self.assertEqual(ad.classify_profile("Headphones (A2DP Stereo)"), "a2dp")
        self.assertEqual(ad.classify_profile("Headset (Hands-Free AG Audio)"), "hfp")
        self.assertEqual(ad.classify_profile("Speakers (Realtek(R) Audio)"), "speaker")
        self.assertEqual(ad.classify_profile("CABLE Output (VB-Audio Virtual Cable)"), "virtual")
        self.assertEqual(ad.classify_profile("Microphone Array (Intel)"), "mic")
        self.assertEqual(ad.classify_profile("Headphones [Loopback]"), "a2dp")
        self.assertEqual(ad.classify_profile("阵列麦克风 (AMD Audio Device)"), "mic")
        self.assertEqual(ad.classify_profile("扬声器 (Realtek(R) Audio)"), "speaker")

    def test_rms(self) -> None:
        self.assertEqual(ad.rms_dbfs(b""), ad.SILENCE_DBFS)
        silence = b"\x00\x00" * 1000
        self.assertLess(ad.rms_dbfs(silence), -100)
        loud = (3000).to_bytes(2, "little", signed=True) * 1000
        self.assertGreater(ad.rms_dbfs(loud), -30)

    def test_preflight(self) -> None:
        ok = ad.evaluate_preflight(-30, -25, "a2dp")
        self.assertTrue(ok["passed"])
        silent = ad.evaluate_preflight(-120, -25, "a2dp")
        self.assertFalse(silent["passed"])
        self.assertTrue(any("对方轨" in r for r in silent["reasons"]))
        hfp = ad.evaluate_preflight(-30, -25, "hfp")
        self.assertFalse(hfp["passed"])
        self.assertTrue(any("HFP" in r for r in hfp["reasons"]))
        mic_only = ad.evaluate_preflight(-120, -25, "a2dp", mic_only=True)
        self.assertTrue(mic_only["passed"])

    def test_capture_plan(self) -> None:
        blocked = ad.check_capture_plan("hfp", "mic")
        self.assertTrue(blocked["blocked"])
        allowed = ad.check_capture_plan("hfp", "mic", allow_hfp=True)
        self.assertFalse(allowed["blocked"])
        warning = ad.check_capture_plan("a2dp", "hfp")
        self.assertFalse(warning["blocked"])
        self.assertTrue(warning["warnings"])

    def test_select_loopback_matches_default_output(self) -> None:
        output = ad.Device(1, "Speakers (Realtek)", 0, 0, 2, 48000, False, True, False, "speaker")
        match = ad.Device(2, "Speakers (Realtek) [Loopback]", 0, 2, 0, 48000, True, False, False, "speaker")
        wrong = ad.Device(3, "Headphones (Bluetooth) [Loopback]", 0, 2, 0, 48000, True, False, False, "a2dp")
        self.assertEqual(ad.select_loopback([output, match, wrong]).index, 2)

        with self.assertRaises(RuntimeError):
            ad.select_loopback([output, wrong])

    def test_select_loopback_single_when_default_unknown(self) -> None:
        only = ad.Device(1, "Speakers [Loopback]", 0, 2, 0, 48000, True, False, False, "speaker")
        self.assertEqual(ad.select_loopback([only]).index, 1)


class TestProbe(unittest.TestCase):
    def test_probe_writes_json(self) -> None:
        d = _workdir()
        try:
            system = ad.Device(1, "Headphones (A2DP)", 0, 2, 0, 16000, True, True, False, "a2dp")
            mic = ad.Device(2, "Microphone (fake)", 0, 1, 0, 16000, False, False, True, "mic")
            fake_result = {
                "seconds": 1.0,
                "system": {"ok": True, "rms_dbfs": -30.0, "peak_dbfs": -20.0, "bytes": 100},
                "mic": {"ok": True, "rms_dbfs": -25.0, "peak_dbfs": -15.0, "bytes": 100},
                "error": "",
            }
            from interview_agent.probe import run_probe

            with mock.patch.object(ad, "list_devices", return_value=[system, mic]), \
                 mock.patch.object(ad, "capture_dual", return_value=fake_result):
                payload = run_probe(seconds=1, out_json=d / "probe.json")
            self.assertTrue((d / "probe.json").exists())
            self.assertTrue(payload["evaluation"]["passed"])
            self.assertEqual(payload["selected"]["system"]["name"], "Headphones (A2DP)")
        finally:
            shutil.rmtree(d, ignore_errors=True)


class TestRecorder(unittest.TestCase):
    def test_segmented_writer(self) -> None:
        d = _workdir()
        try:
            writer = SegmentedWavWriter(str(d / "x.system"), 16000, 1, 1.0)
            writer.write(b"\x00\x00" * 40000)  # 2.5 秒，16kHz 单声道
            writer.close()
            self.assertEqual(len(writer.paths), 3)
            total = 0.0
            for p in writer.paths:
                with wave.open(p, "rb") as w:
                    total += w.getnframes() / w.getframerate()
            self.assertAlmostEqual(total, 2.5, places=2)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_verify_pass(self) -> None:
        d = _workdir()
        try:
            prefix = d / "rec"
            _write_wav(Path(f"{prefix}.system.wav"), 2.0, 3000)
            _write_wav(Path(f"{prefix}.mic.wav"), 2.0, 3000)
            Path(f"{prefix}.json").write_text(
                json.dumps(
                    {
                        "mic_only": False,
                        "segments": {
                            "system": [f"{prefix}.system.wav"],
                            "mic": [f"{prefix}.mic.wav"],
                        },
                    }
                ),
                encoding="utf-8",
            )
            result = verify(str(prefix))
            self.assertTrue(result["passed"], result["reasons"])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_verify_detects_silence(self) -> None:
        d = _workdir()
        try:
            prefix = d / "rec"
            _write_wav(Path(f"{prefix}.system.wav"), 2.0, 0)
            _write_wav(Path(f"{prefix}.mic.wav"), 2.0, 3000)
            Path(f"{prefix}.json").write_text(
                json.dumps(
                    {
                        "mic_only": False,
                        "segments": {
                            "system": [f"{prefix}.system.wav"],
                            "mic": [f"{prefix}.mic.wav"],
                        },
                    }
                ),
                encoding="utf-8",
            )
            result = verify(str(prefix))
            self.assertFalse(result["passed"])
            self.assertTrue(any("静音" in r for r in result["reasons"]))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_record_requires_consent(self) -> None:
        from interview_agent.recorder import record

        with self.assertRaises(PermissionError):
            record("data/raw/consent-test", consent=False)

    def test_record_blocks_hfp_endpoint(self) -> None:
        hfp_system = ad.Device(1, "Headset (Hands-Free AG Audio)", 0, 2, 0, 16000, True, True, False, "hfp")
        mic = ad.Device(2, "Microphone (fake)", 0, 1, 0, 16000, False, False, True, "mic")
        with mock.patch.object(ad, "load_pyaudio", return_value=object()), \
             mock.patch.object(ad, "list_devices", return_value=[hfp_system, mic]):
            with self.assertRaises(RuntimeError):
                record("data/raw/hfp-test", consent=True, preflight_seconds=0)

    def test_record_integration_with_fake_audio(self) -> None:
        d = _workdir()
        prefix = d / "rec"

        class FakeStream:
            def __init__(self, callback, data: bytes):
                self.callback = callback
                self.data = data
                self._stop = threading.Event()
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()

            def _run(self) -> None:
                while not self._stop.is_set():
                    self.callback(self.data, 1024, None, 0)
                    time.sleep(0.01)

            def stop_stream(self) -> None:
                self._stop.set()

            def close(self) -> None:
                self._stop.set()
                self._thread.join(timeout=1)

        class FakePyAudio:
            paInt16 = 8
            paContinue = 0

            def get_host_api_info_by_type(self, _):
                return {"defaultOutputDevice": 0, "index": 0}

            def get_device_info_by_index(self, _):
                return {"name": "Speakers (fake)"}

            def terminate(self):
                return None

        class FakePaModule:
            paInt16 = 8
            paContinue = 0
            PyAudio = FakePyAudio

        system = ad.Device(1, "Headphones (A2DP)", 0, 2, 0, 16000, True, True, False, "a2dp")
        mic = ad.Device(2, "Microphone (fake)", 0, 1, 0, 16000, False, False, True, "mic")

        def fake_open(p, pa, device, chunk, callback=None):
            ch = 2 if device.is_loopback else 1
            data = (3000).to_bytes(2, "little", signed=True) * 1024 * ch
            return FakeStream(callback, data), 16000, ch

        try:
            with mock.patch.object(ad, "load_pyaudio", return_value=FakePaModule), \
                 mock.patch.object(ad, "list_devices", return_value=[system, mic]), \
                 mock.patch.object(ad, "open_capture", side_effect=fake_open):
                meta = record(
                    str(prefix),
                    consent=True,
                    preflight_seconds=0,
                    max_hours=0.0002,
                    segment_minutes=10,
                    no_sleep=True,
                )
            self.assertTrue(Path(f"{prefix}.json").exists())
            self.assertTrue(meta["segments"]["system"])
            self.assertTrue(meta["segments"]["mic"])
            result = verify(str(prefix))
            self.assertTrue(result["passed"], result["reasons"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
