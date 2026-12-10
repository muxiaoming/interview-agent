"""Windows 音频设备枚举、A2DP/HFP 判定、双轨采样与电平计算。

pyaudiowpatch 只在真正枚举/录音时导入，纯逻辑函数可以在没有音频设备的机器上测试。
"""
from __future__ import annotations

import math
import sys
import time
from array import array
from dataclasses import asdict, dataclass

DEFAULT_RMS_THRESHOLD_DBFS = -50.0
SILENCE_DBFS = -120.0

PROFILE_LABELS = {
    "a2dp": "A2DP 立体声",
    "hfp": "HFP 免提/通话",
    "virtual": "虚拟声卡/混音",
    "speaker": "扬声器",
    "mic": "麦克风",
    "unknown": "未知",
}


@dataclass
class Device:
    index: int
    name: str
    host_api: int
    max_input_channels: int
    max_output_channels: int
    default_sample_rate: int
    is_loopback: bool
    is_default_output: bool
    is_default_input: bool
    profile: str

    def to_dict(self) -> dict:
        return asdict(self)


def load_pyaudio():
    try:
        import pyaudiowpatch as pyaudio  # type: ignore

        return pyaudio
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("缺少 pyaudiowpatch。安装：pip install pyaudiowpatch") from exc


def classify_profile(name: str, is_loopback: bool = False) -> str:
    """按设备名判断端点类型。

    Windows 蓝牙常见两个端点：
      - "Headphones (A2DP)" / "Stereo" -> a2dp
      - "Headset (Hands-Free AG Audio)" / "Communications" -> hfp
    """
    n = (name or "").lower()
    if any(k in n for k in ("cable", "voicemeeter", "vb-audio", "virtual audio", "blackhole", "stereo mix", "虚拟", "立体声混音")):
        return "virtual"
    if any(k in n for k in ("hands-free", "handsfree", "headset", "ag audio", "communications", "hfp", "免提", "通话")):
        return "hfp"
    if any(k in n for k in ("headphones", "stereo", "a2dp", "耳机", "立体声")):
        return "a2dp"
    if any(k in n for k in ("speaker", "speakers", "扬声器", "音箱")):
        return "speaker"
    if any(k in n for k in ("microphone", " mic", "mic ", "array", "麦克风", "阵列麦")):
        return "mic"
    return "unknown"


def _default_output_index(p, pyaudio) -> int | None:
    try:
        wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        return int(wasapi["defaultOutputDevice"])
    except Exception:
        return None


def _default_input_index(p) -> int | None:
    try:
        return int(p.get_default_input_device_info()["index"])
    except Exception:
        return None


def list_devices() -> list[Device]:
    pyaudio = load_pyaudio()
    p = pyaudio.PyAudio()
    try:
        wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        wasapi_index = int(wasapi["index"])
        default_out = _default_output_index(p, pyaudio)
        default_in = _default_input_index(p)
        default_out_name = ""
        if default_out is not None:
            try:
                default_out_name = str(p.get_device_info_by_index(default_out)["name"])
            except Exception:
                default_out_name = ""

        devices: list[Device] = []
        others: list[Device] = []
        for i in range(p.get_device_count()):
            try:
                info = p.get_device_info_by_index(i)
            except Exception:
                continue
            name = str(info.get("name", ""))
            is_loopback = bool(info.get("isLoopbackDevice", False))
            is_default_output = (i == default_out) or (
                is_loopback and default_out_name and default_out_name.lower() in name.lower()
            )
            device = Device(
                index=i,
                name=name,
                host_api=int(info.get("hostApi", -1)),
                max_input_channels=int(info.get("maxInputChannels", 0)),
                max_output_channels=int(info.get("maxOutputChannels", 0)),
                default_sample_rate=int(float(info.get("defaultSampleRate", 48000))),
                is_loopback=is_loopback,
                is_default_output=bool(is_default_output),
                is_default_input=(i == default_in),
                profile=classify_profile(name, is_loopback),
            )
            if device.host_api == wasapi_index:
                devices.append(device)
            else:
                others.append(device)
        return devices or others
    finally:
        p.terminate()


def select_loopback(devices: list[Device], query: str | int | None = None) -> Device:
    """选一个可用于捕获的 loopback 设备。

    query 可以是设备 index、输出设备名、或 loopback 名。
    """
    if query not in (None, ""):
        q = str(query).strip()
        if q.isdigit():
            idx = int(q)
            for d in devices:
                if d.index == idx:
                    if d.is_loopback:
                        return d
                    return _loopback_for_output(devices, d)
            raise RuntimeError(f"找不到设备 index={idx}")
        candidates = [d for d in devices if q.lower() in d.name.lower()]
        for d in candidates:
            if d.is_loopback:
                return d
        for d in candidates:
            if d.max_output_channels > 0:
                return _loopback_for_output(devices, d)
        raise RuntimeError(f"找不到匹配设备: {query}")

    # 默认设备必须和回环设备对应，不能“随便拿一个回环”。
    # Win10 上常见坑：会议声音在 Realtek/扬声器，代码却拿到蓝牙耳机的回环，
    # 结果回环能打开但 0 字节，页面只剩麦克风轨。
    default_outputs = [
        d for d in devices
        if d.is_default_output and not d.is_loopback and d.max_output_channels > 0
    ]
    for output in default_outputs:
        try:
            return _loopback_for_output(devices, output)
        except RuntimeError:
            continue

    loops = [d for d in devices if d.is_loopback]
    if len(loops) == 1 and not default_outputs:
        return loops[0]

    default_name = default_outputs[0].name if default_outputs else "未知"
    loop_names = "；".join(d.name for d in loops) or "无"
    raise RuntimeError(
        f"默认输出“{default_name}”没有匹配的 WASAPI 回环设备。"
        f"当前回环：{loop_names}。"
        "请把会议输出切到与回环同名的扬声器/耳机，或先在声音设置里启用该输出。"
    )


def select_system_source(devices: list[Device], query: str | int | None = None) -> Device:
    """选“对方声音”的来源：优先回环；虚拟声卡也可以作为普通输入设备直接录。"""
    if query not in (None, ""):
        q = str(query).strip()
        candidates = [d for d in devices if (q.lower() in d.name.lower()) or (q.isdigit() and d.index == int(q))]
        for d in candidates:
            if d.is_loopback:
                return d
        for d in candidates:
            if d.max_input_channels > 0 and not d.is_loopback and d.profile == "virtual":
                return d
    return select_loopback(devices, query)


def _loopback_for_output(devices: list[Device], output: Device) -> Device:
    base = output.name.lower().replace("[loopback]", "").strip()
    for d in devices:
        if not d.is_loopback:
            continue
        loop_base = d.name.lower().replace("[loopback]", "").strip()
        if base and (base in loop_base or loop_base in base):
            return d
    raise RuntimeError(
        f"输出设备“{output.name}”没有对应的回环设备。"
        "请确认该输出已启用，且会议声音确实走这个设备。"
    )


def select_mic(devices: list[Device], query: str | int | None = None) -> Device:
    if query not in (None, ""):
        q = str(query).strip()
        if q.isdigit():
            idx = int(q)
            for d in devices:
                if d.index == idx and d.max_input_channels > 0 and not d.is_loopback:
                    return d
            raise RuntimeError(f"找不到麦克风 index={idx}")
        for d in devices:
            if d.max_input_channels > 0 and not d.is_loopback and q.lower() in d.name.lower():
                return d
        raise RuntimeError(f"找不到麦克风: {query}")

    for d in devices:
        if d.is_default_input and not d.is_loopback and d.max_input_channels > 0:
            return d
    for d in devices:
        if d.max_input_channels > 0 and not d.is_loopback:
            return d
    raise RuntimeError("没有找到麦克风输入设备")


def rms_dbfs(pcm: bytes) -> float:
    if len(pcm) < 2:
        return SILENCE_DBFS
    usable = len(pcm) - (len(pcm) % 2)
    if usable <= 0:
        return SILENCE_DBFS
    samples = array("h")
    samples.frombytes(pcm[:usable])
    if sys.byteorder != "little":
        samples.byteswap()
    if not samples:
        return SILENCE_DBFS
    mean_sq = sum(float(x) * float(x) for x in samples) / len(samples)
    if mean_sq <= 0:
        return SILENCE_DBFS
    return round(20.0 * math.log10(math.sqrt(mean_sq) / 32768.0), 2)


def peak_dbfs(pcm: bytes) -> float:
    if len(pcm) < 2:
        return SILENCE_DBFS
    usable = len(pcm) - (len(pcm) % 2)
    samples = array("h")
    samples.frombytes(pcm[:usable])
    if sys.byteorder != "little":
        samples.byteswap()
    if not samples:
        return SILENCE_DBFS
    peak = max(abs(min(samples)), abs(max(samples)))
    if peak <= 0:
        return SILENCE_DBFS
    return round(20.0 * math.log10(peak / 32768.0), 2)


def open_capture(p, pyaudio, device: Device, chunk: int, callback=None):
    if device.max_input_channels <= 0:
        raise RuntimeError(f"设备不可作为输入: {device.name}")
    rate = int(device.default_sample_rate or 48000)
    channels = 1 if not device.is_loopback else min(2, device.max_input_channels)
    kwargs = {"stream_callback": callback} if callback is not None else {}
    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=device.index,
            frames_per_buffer=chunk,
            **kwargs,
        )
    except Exception:
        channels = min(2, device.max_input_channels)
        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=device.index,
            frames_per_buffer=chunk,
            **kwargs,
        )
    return stream, rate, channels


def capture_dual(
    system: Device | None,
    mic: Device | None,
    seconds: float,
    chunk: int = 1024,
) -> dict:
    """同时打开 system 回环和 mic，录 seconds 秒，返回两轨 RMS/峰值。

    同时打开很重要：蓝牙麦克风一开可能触发 HFP，必须按真实录音状态测试。
    system 为 None 时只测麦克风（mic-only 预检）。
    """
    pyaudio = load_pyaudio()
    p = pyaudio.PyAudio()
    result = {
        "seconds": float(seconds),
        "system": {"ok": False, "rms_dbfs": SILENCE_DBFS, "peak_dbfs": SILENCE_DBFS, "bytes": 0},
        "mic": {"ok": False, "rms_dbfs": SILENCE_DBFS, "peak_dbfs": SILENCE_DBFS, "bytes": 0},
        "error": "",
    }
    sys_stream = None
    mic_stream = None
    try:
        sys_rate = 0
        sys_remaining = 0
        sys_pcm = bytearray()
        if system is not None:
            sys_stream, sys_rate, sys_ch = open_capture(p, pyaudio, system, chunk)
            sys_remaining = int(sys_rate * max(0.1, seconds))

        mic_rate = 0
        mic_ch = 1
        mic_remaining = 0
        mic_pcm = bytearray()
        if mic is not None:
            try:
                mic_stream, mic_rate, mic_ch = open_capture(p, pyaudio, mic, chunk)
                mic_remaining = int(mic_rate * max(0.1, seconds))
            except Exception as exc:  # noqa: BLE001
                result["error"] = f"麦克风打开失败: {exc}"

        while sys_remaining > 0 or mic_remaining > 0:
            if sys_stream is not None and sys_remaining > 0:
                n = min(chunk, sys_remaining)
                data = sys_stream.read(n, exception_on_overflow=False)
                sys_pcm.extend(data)
                sys_remaining -= n
            if mic_stream is not None and mic_remaining > 0:
                n = min(chunk, mic_remaining)
                data = mic_stream.read(n, exception_on_overflow=False)
                mic_pcm.extend(data)
                mic_remaining -= n

        if sys_stream is not None:
            result["system"] = {
                "ok": True,
                "rms_dbfs": rms_dbfs(bytes(sys_pcm)),
                "peak_dbfs": peak_dbfs(bytes(sys_pcm)),
                "bytes": len(sys_pcm),
                "rate": sys_rate,
                "channels": sys_ch,
            }
        if mic_stream is not None:
            result["mic"] = {
                "ok": True,
                "rms_dbfs": rms_dbfs(bytes(mic_pcm)),
                "peak_dbfs": peak_dbfs(bytes(mic_pcm)),
                "bytes": len(mic_pcm),
                "rate": mic_rate,
                "channels": mic_ch,
            }
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"采样失败: {exc}"
    finally:
        for s in (sys_stream, mic_stream):
            if s is not None:
                try:
                    s.stop_stream()
                    s.close()
                except Exception:
                    pass
        p.terminate()
    return result


def check_capture_plan(
    system_profile: str | None,
    mic_profile: str,
    mic_only: bool = False,
    allow_hfp: bool = False,
) -> dict:
    reasons: list[str] = []
    warnings: list[str] = []
    if not mic_only and system_profile == "hfp" and not allow_hfp:
        reasons.append(
            "检测到 HFP/免提端点。蓝牙麦克风启用时，端点回环很可能录到 0 字节。"
            "请先禁用 HFP 播放/录音端点、只保留 A2DP；或使用 --allow-hfp 强制测试。"
        )
    if mic_profile == "hfp":
        warnings.append("麦克风是 HFP/免提端点；打开它可能把蓝牙切到 HFP，导致对方轨静音。")
    return {"blocked": bool(reasons), "reasons": reasons, "warnings": warnings}


def evaluate_preflight(
    system_db: float,
    mic_db: float,
    system_profile: str,
    mic_only: bool = False,
    threshold: float = DEFAULT_RMS_THRESHOLD_DBFS,
) -> dict:
    reasons: list[str] = []
    warnings: list[str] = []
    if not mic_only:
        if system_profile == "hfp":
            reasons.append("当前输出是 HFP/免提端点；蓝牙麦克风启用时，端点回环很可能录到 0 字节。")
        if system_db < threshold:
            reasons.append(f"对方轨电平 {system_db:.1f} dBFS，低于阈值 {threshold:.1f} dBFS（可能静音/选错设备/HFP）。")
        if system_db > -6:
            warnings.append("对方轨接近削波，建议降低会议音量。")
    if mic_db < threshold:
        reasons.append(f"麦克风电平 {mic_db:.1f} dBFS，低于阈值 {threshold:.1f} dBFS（可能静音/选错麦克风）。")
    return {"passed": not reasons, "reasons": reasons, "warnings": warnings}


def profile_label(profile: str) -> str:
    return PROFILE_LABELS.get(profile, profile)


def describe_device(d: Device) -> str:
    flags = []
    if d.is_loopback:
        flags.append("loopback")
    if d.is_default_output:
        flags.append("默认输出")
    if d.is_default_input:
        flags.append("默认输入")
    return f"[{d.index}] {d.name} ({profile_label(d.profile)}{', ' + ', '.join(flags) if flags else ''})"
