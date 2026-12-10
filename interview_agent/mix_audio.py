"""把同一场录音的 system/mic 分段合成一条可转写的单声道 WAV。

只做 PCM 叠加，不改变时间轴，不重排语义。输出用于“录完直接生成复盘”；
原始两轨仍保留在 data/raw，试听和复核以原始轨为准。
"""
from __future__ import annotations

import array
import wave
from pathlib import Path


def _read_mono(path: Path) -> tuple[array.array, int]:
    with wave.open(str(path), "rb") as reader:
        if reader.getsampwidth() != 2:
            raise ValueError(f"只支持 16-bit PCM WAV：{path.name}")
        rate = reader.getframerate()
        channels = reader.getnchannels()
        frames = reader.readframes(reader.getnframes())
    data = array.array("h")
    data.frombytes(frames)
    if channels == 1:
        return data, rate
    if channels < 1:
        raise ValueError(f"音频声道数异常：{path.name}")
    mono = array.array("h", [0]) * (len(data) // channels)
    for i in range(0, len(data) - channels + 1, channels):
        mono[i // channels] = int(sum(data[i:i + channels]) / channels)
    return mono, rate


def mix_tracks(system_files: list[Path], mic_files: list[Path], out: Path) -> float:
    """把两轨按段叠加为单声道 WAV；返回时长（秒）。

    两轨段数不一致时按较长的一轨补齐，缺的一段按静音处理。
    """
    system_files = [Path(p) for p in system_files]
    mic_files = [Path(p) for p in mic_files]
    if not system_files or not mic_files:
        raise ValueError("缺少 system 或 mic 轨，无法生成复盘")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    count = max(len(system_files), len(mic_files))
    pairs: list[tuple[array.array, array.array]] = []
    rate = 0
    for i in range(count):
        s, s_rate = _read_mono(system_files[i]) if i < len(system_files) else (array.array("h"), 0)
        m, m_rate = _read_mono(mic_files[i]) if i < len(mic_files) else (array.array("h"), 0)
        if s_rate and m_rate and s_rate != m_rate:
            raise ValueError("两轨采样率不一致，无法无损合并")
        rate = rate or s_rate or m_rate
        if not rate:
            raise ValueError("没有可用的音频段")
        pairs.append((s, m))

    with wave.open(str(out), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        for s, m in pairs:
            n = max(len(s), len(m))
            mixed = array.array("h", [0]) * n
            for i in range(n):
                value = int(((s[i] if i < len(s) else 0) + (m[i] if i < len(m) else 0)) * 0.7)
                if value > 32767:
                    value = 32767
                elif value < -32768:
                    value = -32768
                mixed[i] = value
            writer.writeframes(mixed.tobytes())
    return sum(max(len(s), len(m)) for s, m in pairs) / float(rate)
