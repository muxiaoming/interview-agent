"""Windows 双轨录音：WASAPI 回环（对方）+ 麦克风（我），带预检、分段落盘、健康检查。

依赖：pip install pyaudiowpatch
用法：
  python -m interview_agent.recorder --out data/raw/2026-12-09_1430_公司 --consent
  python -m interview_agent.recorder --out ... --consent --device "Headphones" --mic-device "Microphone"
  python -m interview_agent.recorder --out ... --consent --auto wemeetapp,TencentMeeting
停止：Ctrl+C，或创建 <out>.stop 文件。
"""
from __future__ import annotations

import argparse
import json
import queue
import shutil
import subprocess
import sys
import threading
import time
import wave
from datetime import datetime
from pathlib import Path

from . import audio_devices as ad

DEFAULT_SEGMENT_MINUTES = 10.0
MIN_FREE_GB = 0.5
SILENCE_WARN_DBFS = -55.0
SILENCE_WARN_SECONDS = 60.0


class SegmentedWavWriter:
    """按固定时长切分 WAV；segment_seconds<=0 时写单个文件。"""

    def __init__(self, prefix: str, rate: int, channels: int, segment_seconds: float):
        self.prefix = prefix
        self.rate = int(rate)
        self.channels = max(1, int(channels))
        self.bytes_per_frame = 2 * self.channels
        self.segment_frames = int(self.rate * segment_seconds) if segment_seconds and segment_seconds > 0 else 0
        self._w = None
        self._index = 0
        self._frames = 0
        self._written_frames = 0
        self.paths: list[str] = []

    def _open_next(self) -> None:
        if self._w is not None:
            self._w.close()
        if self.segment_frames:
            path = f"{self.prefix}.{self._index:03d}.wav"
            self._index += 1
        else:
            path = f"{self.prefix}.wav"
        self._w = wave.open(path, "wb")
        self._w.setnchannels(self.channels)
        self._w.setsampwidth(2)
        self._w.setframerate(self.rate)
        self._frames = 0
        self.paths.append(path)

    def write(self, data: bytes) -> None:
        if not data:
            return
        view = memoryview(data)
        usable = len(view) - (len(view) % self.bytes_per_frame)
        if usable <= 0:
            return
        view = view[:usable]
        while len(view) > 0:
            if self._w is None:
                self._open_next()
            if self.segment_frames:
                capacity = self.segment_frames - self._frames
                if capacity <= 0:
                    self._open_next()
                    continue
            else:
                capacity = len(view) // self.bytes_per_frame
            take_frames = min(capacity, len(view) // self.bytes_per_frame)
            if take_frames <= 0:
                break
            take_bytes = take_frames * self.bytes_per_frame
            self._w.writeframes(view[:take_bytes])
            self._frames += take_frames
            self._written_frames += take_frames
            view = view[take_bytes:]

    def total_frames(self) -> int:
        return self._written_frames

    def close(self) -> None:
        if self._w is not None:
            self._w.close()
            self._w = None

    def duration_sec(self) -> float:
        total = 0.0
        for p in self.paths:
            try:
                with wave.open(p, "rb") as w:
                    total += w.getnframes() / max(1, w.getframerate())
            except Exception:
                pass
        return total


class LevelMeter:
    def __init__(self) -> None:
        self._levels = {"system": ad.SILENCE_DBFS, "mic": ad.SILENCE_DBFS}
        self._lock = threading.Lock()
        self._count = {"system": 0, "mic": 0}

    def update(self, track: str, data: bytes) -> None:
        self._count[track] = self._count.get(track, 0) + 1
        if self._count[track] % 20 != 0:
            return
        level = ad.rms_dbfs(data)
        with self._lock:
            self._levels[track] = level

    def get(self, track: str) -> float:
        with self._lock:
            return self._levels.get(track, ad.SILENCE_DBFS)


def _pump(
    writer: SegmentedWavWriter,
    q: queue.Queue,
    stop: threading.Event,
    silence_filler: "SilenceFiller | None" = None,
) -> None:
    """把队列里的音频块写入 writer。

    silence_filler 不为空时（用于回环轨）：某些声卡在扬声器静音时完全不推送
    回调，会导致对方轨 0 字节、时长为 0。此时按真实经过时间补写静音帧，
    保证两轨始终有文件且时长对齐；有真实数据时自动让位。
    """
    try:
        while not stop.is_set() or not q.empty():
            try:
                writer.write(q.get(timeout=0.5))
                if silence_filler is not None:
                    silence_filler.mark_data()
            except queue.Empty:
                if silence_filler is not None:
                    silence_filler.fill(writer)
    finally:
        writer.close()


class SilenceFiller:
    """按经过时间补足静音帧，只在回环轨静音时工作。"""

    def __init__(self) -> None:
        self._start = time.monotonic()
        self._last_data = self._start

    def mark_data(self) -> None:
        self._last_data = time.monotonic()

    def fill(self, writer: SegmentedWavWriter) -> None:
        # 只在最近 2 秒都没有真实数据时才补，避免与正常回调重叠
        if time.monotonic() - self._last_data < 2.0:
            return
        expected = int((time.monotonic() - self._start) * writer.rate)
        missing = expected - writer.total_frames()
        if missing <= 0:
            return
        # 一次最多补 1 秒，防止卡顿时瞬间写入大量静音
        frames = min(missing, writer.rate)
        writer.write(b"\x00\x00" * writer.channels * frames)


def _set_sleep_block(enable: bool) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        es_continuous = 0x80000000
        es_system_required = 0x00000001
        flags = es_continuous | (es_system_required if enable else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


def _process_running(names: list[str]) -> bool:
    if not names:
        return False
    try:
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            errors="ignore",
            timeout=10,
        ).stdout.lower()
    except Exception:
        return False
    return any(n.lower() in out for n in names)


def _wait_for_process(names: list[str], stop_path: Path, max_wait_seconds: float = 1800.0) -> bool:
    if not names:
        return True
    print(f"[rec] 等待进程: {', '.join(names)}（最长 30 分钟，Ctrl+C 取消）")
    started = time.time()
    while time.time() - started < max_wait_seconds:
        if stop_path.exists():
            return False
        if _process_running(names):
            print("[rec] 检测到会议进程")
            return True
        time.sleep(2.0)
    return False


def _default_output_name(p, pyaudio) -> str:
    try:
        wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        return str(p.get_device_info_by_index(wasapi["defaultOutputDevice"])["name"])
    except Exception:
        return ""


def _disk_free_gb(path: Path) -> float:
    try:
        return shutil.disk_usage(path).free / (1024**3)
    except Exception:
        return 999.0


def record(
    out_prefix: str,
    mic_only: bool = False,
    auto: str | None = None,
    max_hours: float = 3.0,
    stop_file: str | None = None,
    device: str | int | None = None,
    mic_device: str | int | None = None,
    preflight_seconds: float = 10.0,
    segment_minutes: float = DEFAULT_SEGMENT_MINUTES,
    consent: bool = False,
    allow_hfp: bool = False,
    chunk: int = 1024,
    no_sleep: bool = False,
) -> dict:
    if not consent:
        raise PermissionError("未确认已告知同意。请加 --consent 并确保已告知面试官/符合当地法律。")

    pyaudio = ad.load_pyaudio()
    out = Path(out_prefix)
    out.parent.mkdir(parents=True, exist_ok=True)
    stop_path = Path(stop_file) if stop_file else Path(f"{out}.stop")
    if stop_path.exists():
        stop_path.unlink()

    devices = ad.list_devices()
    system = None if mic_only else ad.select_system_source(devices, device)
    mic = ad.select_mic(devices, mic_device)
    print(f"[rec] 对方设备: {ad.describe_device(system) if system else '无（mic-only）'}")
    print(f"[rec] 麦克风: {ad.describe_device(mic)}")

    plan = ad.check_capture_plan(
        system.profile if system is not None else None,
        mic.profile,
        mic_only=mic_only,
        allow_hfp=allow_hfp,
    )
    for warning in plan["warnings"]:
        print(f"[!] {warning}")
    if plan["blocked"]:
        raise RuntimeError("\n".join(plan["reasons"]))

    auto_names = [x.strip() for x in (auto or "").split(",") if x.strip()]
    try:
        if auto_names and not _wait_for_process(auto_names, stop_path):
            raise RuntimeError("等待会议进程超时/取消；未开始录音。")
    except KeyboardInterrupt as exc:
        raise RuntimeError("等待会议进程被 Ctrl+C 取消") from exc
    if auto_names and preflight_seconds and preflight_seconds > 0:
        print("[rec] 自动模式：进入会议后先做 10 秒预检，请在这 10 秒内说话/让会议出声；不想等可加 --no-preflight")

    preflight: dict | None = None
    if preflight_seconds and preflight_seconds > 0:
        print(f"[rec] 预检 {preflight_seconds:.0f} 秒：请让会议/播放器出声，并正常说话……")
        try:
            pf = ad.capture_dual(system, mic, preflight_seconds, chunk=chunk)
        except KeyboardInterrupt as exc:
            raise RuntimeError("预检被 Ctrl+C 取消") from exc
        evaluation = ad.evaluate_preflight(
            pf["system"]["rms_dbfs"],
            pf["mic"]["rms_dbfs"],
            system.profile if system else "unknown",
            mic_only=mic_only,
        )
        if allow_hfp:
            evaluation["reasons"] = [r for r in evaluation["reasons"] if "HFP" not in r]
            evaluation["passed"] = not evaluation["reasons"]
        preflight = {"seconds": preflight_seconds, "result": pf, "evaluation": evaluation}
        print(
            f"[rec] 预检电平：对方 {pf['system']['rms_dbfs']:.1f} dBFS / 我 {pf['mic']['rms_dbfs']:.1f} dBFS"
        )
        if not evaluation["passed"]:
            raise RuntimeError("预检失败：\n- " + "\n- ".join(evaluation["reasons"]))
        for w in evaluation["warnings"]:
            print(f"[rec] 警告：{w}")

    p = pyaudio.PyAudio()
    stop_event = threading.Event()
    threads: list[threading.Thread] = []
    streams = []
    writers: list[SegmentedWavWriter] = []
    levels = LevelMeter()
    started = time.time()
    initial_output = _default_output_name(p, pyaudio)

    try:
        segment_seconds = max(0.0, float(segment_minutes)) * 60.0
        system_writer: SegmentedWavWriter | None = None
        if system is not None:
            q_sys: queue.Queue = queue.Queue()

            def cb_sys(data, n, tinfo, status, _q=q_sys):
                _q.put(data)
                levels.update("system", data)
                return (None, pyaudio.paContinue)

            sys_stream, sys_rate, sys_ch = ad.open_capture(p, pyaudio, system, chunk, callback=cb_sys)
            streams.append(sys_stream)
            system_writer = SegmentedWavWriter(f"{out}.system", sys_rate, sys_ch, segment_seconds)
            writers.append(system_writer)
            sys_filler = SilenceFiller()
            t = threading.Thread(target=_pump, args=(system_writer, q_sys, stop_event, sys_filler), daemon=True)
            t.start()
            threads.append(t)

        q_mic: queue.Queue = queue.Queue()

        def cb_mic(data, n, tinfo, status, _q=q_mic):
            _q.put(data)
            levels.update("mic", data)
            return (None, pyaudio.paContinue)

        mic_stream, mic_rate, mic_ch = ad.open_capture(p, pyaudio, mic, chunk, callback=cb_mic)
        streams.append(mic_stream)
        mic_writer = SegmentedWavWriter(f"{out}.mic", mic_rate, mic_ch, segment_seconds)
        writers.append(mic_writer)
        t = threading.Thread(target=_pump, args=(mic_writer, q_mic, stop_event), daemon=True)
        t.start()
        threads.append(t)

        if not no_sleep:
            _set_sleep_block(True)

        print(f"[rec] 开始录音 -> {out}.system*.wav / {out}.mic*.wav")
        if auto:
            print(f"[rec] 等待进程: {auto}（超时 30 分钟）")

        auto_names = [x.strip() for x in (auto or "").split(",") if x.strip()]
        seen = bool(auto_names)
        gone_at: float | None = None
        silent_since: float | None = None
        silent_warned = False
        last_device_check = 0.0

        while True:
            if stop_path.exists():
                print("[rec] 收到停止文件，停止")
                break
            elapsed = time.time() - started
            if elapsed > max_hours * 3600:
                print("[rec] 达到最大时长，停止")
                break
            free_gb = _disk_free_gb(out.parent)
            if free_gb < MIN_FREE_GB:
                print(f"[rec] 磁盘剩余 {free_gb:.1f}GB，停止")
                break
            if not mic_only and system_writer is not None:
                level = levels.get("system")
                if level < SILENCE_WARN_DBFS:
                    if silent_since is None:
                        silent_since = time.time()
                    elif time.time() - silent_since > SILENCE_WARN_SECONDS and not silent_warned:
                        print(f"[!] 对方轨已低于 {SILENCE_WARN_DBFS} dBFS 超过 1 分钟，请检查耳机/蓝牙/音量")
                        silent_warned = True
                else:
                    silent_since = None
                    silent_warned = False
            now = time.time()
            if now - last_device_check > 2 and system is not None:
                current = _default_output_name(p, pyaudio)
                if initial_output and current and current != initial_output:
                    print(f"[!] 默认输出设备已变化：{initial_output} -> {current}，安全停止")
                    break
                last_device_check = now
            if auto_names:
                running = _process_running(auto_names)
                if running:
                    if not seen:
                        print("[rec] 检测到会议进程，继续录音")
                    seen = True
                    gone_at = None
                elif seen:
                    if gone_at is None:
                        gone_at = time.time()
                    elif time.time() - gone_at > 30:
                        print("[rec] 会议进程已退出 30 秒，停止")
                        break
                elif elapsed > 1800:
                    print("[rec] 等待会议进程超时，停止")
                    break
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[rec] 收到 Ctrl+C，停止并保存已录内容")
    finally:
        for s in streams:
            try:
                s.stop_stream()
                s.close()
            except Exception:
                pass
        stop_event.set()
        for t in threads:
            t.join(timeout=10)
        for w in writers:
            w.close()
        try:
            p.terminate()
        except Exception:
            pass
        if not no_sleep:
            _set_sleep_block(False)
        if stop_path.exists():
            stop_path.unlink()

    duration = round(time.time() - started, 1)
    segments = {w.prefix.rsplit(".", 1)[-1]: w.paths for w in writers}
    adapter = "virtual_cable" if system is not None and system.profile == "virtual" else "endpoint_loopback"
    meta = {
        "started_at": datetime.fromtimestamp(started).astimezone().isoformat(timespec="seconds"),
        "ended_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "duration_sec": duration,
        "consent": True,
        "adapter": adapter,
        "mic_only": mic_only,
        "devices": {
            "system": system.to_dict() if system else None,
            "mic": mic.to_dict(),
        },
        "preflight": preflight,
        "segments": segments,
        "settings": {
            "segment_minutes": segment_minutes,
            "max_hours": max_hours,
            "allow_hfp": allow_hfp,
            "no_sleep": no_sleep,
        },
    }
    Path(f"{out}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[rec] 已保存 {out}.json（{duration:.0f} 秒）")
    return meta


def _inspect_wav(path: str) -> dict:
    with wave.open(path, "rb") as w:
        frames = w.getnframes()
        rate = w.getframerate()
        channels = w.getnchannels()
        width = w.getsampwidth()
        if frames <= 0:
            return {"path": path, "duration": 0.0, "rate": rate, "channels": channels, "rms_dbfs": ad.SILENCE_DBFS}
        # 采样开头、middle、结尾各最多 10 秒，避免把 1 小时文件整段读进内存
        positions = [0, max(0, frames // 2 - rate * 5), max(0, frames - rate * 10)]
        best = ad.SILENCE_DBFS
        for pos in positions:
            w.setpos(pos)
            n = min(frames - pos, rate * 10)
            if n <= 0:
                continue
            data = w.readframes(n)
            if width != 2:
                continue
            best = max(best, ad.rms_dbfs(data))
    return {
        "path": path,
        "duration": round(frames / max(1, rate), 2),
        "rate": rate,
        "channels": channels,
        "rms_dbfs": best,
    }


def verify(prefix: str) -> dict:
    base = Path(prefix)
    meta_path = Path(f"{base}.json")
    meta = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    segments = meta.get("segments") or {}
    sys_paths = segments.get("system") or sorted(str(p) for p in base.parent.glob(f"{base.name}.system*.wav"))
    mic_paths = segments.get("mic") or sorted(str(p) for p in base.parent.glob(f"{base.name}.mic*.wav"))
    mic_only = bool(meta.get("mic_only", not sys_paths))

    sys_info = [_inspect_wav(p) for p in sys_paths if Path(p).exists()]
    mic_info = [_inspect_wav(p) for p in mic_paths if Path(p).exists()]
    sys_dur = round(sum(i["duration"] for i in sys_info), 2)
    mic_dur = round(sum(i["duration"] for i in mic_info), 2)
    sys_rms = max((i["rms_dbfs"] for i in sys_info), default=ad.SILENCE_DBFS)
    mic_rms = max((i["rms_dbfs"] for i in mic_info), default=ad.SILENCE_DBFS)

    reasons: list[str] = []
    if not mic_only:
        if sys_dur <= 0:
            reasons.append("对方轨没有文件/时长为 0")
        elif sys_rms < -55:
            reasons.append(f"对方轨峰值采样 RMS {sys_rms:.1f} dBFS，疑似静音")
        if mic_dur <= 0:
            reasons.append("我的轨没有文件/时长为 0")
        elif mic_rms < -55:
            reasons.append(f"我的轨峰值采样 RMS {mic_rms:.1f} dBFS，疑似静音")
        if sys_dur > 0 and mic_dur > 0:
            diff = abs(sys_dur - mic_dur)
            if diff > max(5.0, max(sys_dur, mic_dur) * 0.01):
                reasons.append(f"双轨时长差 {diff:.1f}s，可能断流")
    else:
        if mic_dur <= 0:
            reasons.append("我的轨没有文件/时长为 0")
        elif mic_rms < -55:
            reasons.append(f"我的轨峰值采样 RMS {mic_rms:.1f} dBFS，疑似静音")

    result = {
        "prefix": str(base),
        "mic_only": mic_only,
        "system": {"duration": sys_dur, "rms_dbfs": sys_rms, "files": sys_info},
        "mic": {"duration": mic_dur, "rms_dbfs": mic_rms, "files": mic_info},
        "passed": not reasons,
        "reasons": reasons,
        "meta": meta,
    }

    print("== 录音校验 ==")
    print(f"  对方轨: {sys_dur:.1f}s，采样 RMS {sys_rms:.1f} dBFS，{len(sys_info)} 个文件")
    print(f"  我的轨: {mic_dur:.1f}s，采样 RMS {mic_rms:.1f} dBFS，{len(mic_info)} 个文件")
    if reasons:
        for r in reasons:
            print(f"  [失败] {r}")
    else:
        print("  [通过] 双轨有时长、有声音")
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Windows 双轨录音（WASAPI 回环 + 麦克风）")
    ap.add_argument("--out", required=True, help="输出前缀，不带扩展名")
    ap.add_argument("--mic-only", action="store_true", help="只录麦克风")
    ap.add_argument("--auto", default="", help="逗号分隔的进程名，检测到就开始、退出后停止")
    ap.add_argument("--max-hours", type=float, default=3.0)
    ap.add_argument("--stop-file", default=None)
    ap.add_argument("--device", default=None, help="输出设备名/index；默认用默认输出的回环")
    ap.add_argument("--mic-device", default=None, help="麦克风名/index；默认用默认输入")
    ap.add_argument("--preflight-seconds", type=float, default=10.0)
    ap.add_argument("--no-preflight", action="store_true")
    ap.add_argument("--segment-minutes", type=float, default=DEFAULT_SEGMENT_MINUTES)
    ap.add_argument("--consent", action="store_true", help="确认已告知同意/符合当地法律")
    ap.add_argument("--allow-hfp", action="store_true", help="允许 HFP 端点（不推荐）")
    ap.add_argument("--no-sleep", action="store_true")
    args = ap.parse_args()

    if not args.consent:
        print("[x] 需要 --consent：确认已告知面试官并符合当地录音法律。", file=sys.stderr)
        return 2
    try:
        record(
            args.out,
            mic_only=args.mic_only,
            auto=args.auto,
            max_hours=args.max_hours,
            stop_file=args.stop_file,
            device=args.device,
            mic_device=args.mic_device,
            preflight_seconds=0 if args.no_preflight else args.preflight_seconds,
            segment_minutes=args.segment_minutes,
            consent=True,
            allow_hfp=args.allow_hfp,
            no_sleep=args.no_sleep,
        )
    except (RuntimeError, PermissionError) as exc:
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
