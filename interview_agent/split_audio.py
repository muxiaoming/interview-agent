"""把单轨手机录音按说话人时间段拆成近似双轨。

这不是盲源分离：同一时间片里两个人的声音无法被拆开。这里采用“时间段门控”：
面试官片段写入 system.wav，候选人片段写入 mic.wav；重叠段按策略保留在两边。
mixed.wav 是原音频的解码结果，用于对照试听。
"""
from __future__ import annotations

import json
import wave
from array import array
from pathlib import Path

from . import transcript

DEFAULT_RATE = 16000


def _to_mono(data: bytes, channels: int) -> array:
    pcm = array("h")
    pcm.frombytes(data)
    if channels <= 1:
        return pcm
    # 手机录音通常是单声道；立体声时做简单平均，避免只取左声道丢信息。
    out = array("h", [0]) * (len(pcm) // channels)
    for i in range(len(out)):
        base = i * channels
        out[i] = sum(pcm[base + j] for j in range(channels)) // channels
    return out


def _decode_wav(path: Path) -> tuple[array, int]:
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("只支持 16-bit PCM WAV；请先转成 16-bit")
        channels = w.getnchannels()
        rate = w.getframerate()
        frames = w.readframes(w.getnframes())
    return _to_mono(frames, channels), rate


def _decode_av(path: Path, rate: int) -> tuple[array, int]:
    try:
        import av
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "拆分 m4a/mp3/webm 需要 PyAV（安装 faster-whisper 会一起装上）："
            "uv pip install faster-whisper"
        ) from exc

    out = array("h")
    container = av.open(str(path))
    try:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError(f"文件里没有音频流: {path}")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
        for frame in container.decode(stream):
            for new in resampler.resample(frame) or []:
                out.frombytes(new.to_ndarray().tobytes())
        for new in resampler.resample(None) or []:
            out.frombytes(new.to_ndarray().tobytes())
    finally:
        container.close()
    return out, rate


def _decode(path: Path, rate: int) -> tuple[array, int]:
    if path.suffix.lower() == ".wav":
        return _decode_wav(path)
    return _decode_av(path, rate)


def _speaker_targets(speaker: str) -> tuple[str, ...]:
    if speaker == "interviewer":
        return ("system",)
    if speaker == "candidate":
        return ("mic",)
    # 标签不明时两边都保留，避免丢音；不假装它是干净分轨。
    return ("system", "mic")


def _clean_segments(segments: list[dict], duration: float) -> list[dict]:
    cleaned: list[dict] = []
    for raw in segments:
        try:
            start = max(0.0, float(raw.get("start", 0)))
            end = min(duration, float(raw.get("end", 0)))
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        cleaned.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "speaker": transcript.normalize_speaker(raw.get("speaker")),
                "text": str(raw.get("text", "") or ""),
            }
        )
    cleaned.sort(key=lambda s: (s["start"], s["end"]))
    # 单轨录音没有可靠说话人时，沿用项目已有的问句/交替启发式。
    if any(s["speaker"] == "unknown" for s in cleaned):
        cleaned = transcript.infer_unknown_speakers(cleaned)
    return cleaned


def _find_overlaps(segments: list[dict]) -> list[dict]:
    overlaps: list[dict] = []
    for i, a in enumerate(segments):
        for b in segments[i + 1 :]:
            if b["start"] >= a["end"]:
                break
            if a["speaker"] == b["speaker"]:
                continue
            start = max(a["start"], b["start"])
            end = min(a["end"], b["end"])
            if end > start:
                overlaps.append(
                    {
                        "start": round(start, 3),
                        "end": round(end, 3),
                        "speakers": sorted({a["speaker"], b["speaker"]}),
                    }
                )
    return overlaps


def _write_wav(path: Path, pcm: array, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def split_single_track(
    audio_path: str | Path,
    segments: list[dict],
    out_dir: str | Path,
    *,
    policy: str = "duplicate_overlap",
    rate: int = DEFAULT_RATE,
) -> dict:
    """生成 system.wav / mic.wav / mixed.wav 和 speakers.json。

    重叠段默认同时保留在 system 与 mic 中（policy=duplicate_overlap），
    因此两个文件都不是严格“只有一个人”的纯音轨；这是时间段门控的固有限制。
    """
    src = Path(audio_path)
    if not src.exists():
        raise FileNotFoundError(src)
    if policy != "duplicate_overlap":
        raise ValueError("目前只支持 duplicate_overlap（重叠段两边都保留）")

    pcm, actual_rate = _decode(src, rate)
    if not pcm:
        raise ValueError(f"音频为空: {src}")
    duration = len(pcm) / actual_rate
    cleaned = _clean_segments(segments, duration)
    if not cleaned:
        raise ValueError("没有可用于拆分的时间段")

    system = array("h", [0]) * len(pcm)
    mic = array("h", [0]) * len(pcm)
    buffers = {"system": system, "mic": mic}
    for seg in cleaned:
        start = max(0, min(len(pcm), int(round(seg["start"] * actual_rate))))
        end = max(0, min(len(pcm), int(round(seg["end"] * actual_rate))))
        if end <= start:
            continue
        for target in _speaker_targets(seg["speaker"]):
            buffers[target][start:end] = pcm[start:end]

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    _write_wav(out / "system.wav", system, actual_rate)
    _write_wav(out / "mic.wav", mic, actual_rate)
    _write_wav(out / "mixed.wav", pcm, actual_rate)

    overlaps = _find_overlaps(cleaned)
    payload = {
        "source": src.name,
        "policy": policy,
        "sample_rate": actual_rate,
        "channels": 1,
        "duration_sec": round(duration, 3),
        "files": {
            "system": "audio/system.wav",
            "mic": "audio/mic.wav",
            "mixed": "audio/mixed.wav",
        },
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
        "segments": cleaned,
        "note": "时间段门控，不是盲源分离；重叠段在 system/mic 中都会保留双方声音。",
    }
    (out / "speakers.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload
