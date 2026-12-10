"""语音转写（可选依赖 faster-whisper）。

默认不安装；安装后支持 m4a/mp3/wav/mp4 等，双轨文件分别转写。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# 默认把 HF 模型缓存放到项目内，避免 Windows 用户目录/.cache 不可写时下载失败。
# 用 .hf-cache2：旧 .hf-cache 在受管环境里曾被写坏且无法删除，保留不动。
_HF_CACHE = Path(__file__).resolve().parent.parent / ".hf-cache2"
os.environ.setdefault("HF_HOME", str(_HF_CACHE))
os.environ.setdefault("HF_HUB_CACHE", str(_HF_CACHE / "hub"))


def transcribe_file(
    path: str | Path,
    model_size: str = "small",
    language: str = "zh",
    device: str = "cpu",
    compute_type: str = "int8",
) -> dict:
    try:
        from faster_whisper import WhisperModel
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "缺少 faster-whisper。安装：pip install faster-whisper\n"
            "或先把手机录音转成 JSON/文本再 ingest。"
        ) from exc

    p = Path(path)
    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments, info = model.transcribe(
        str(p),
        language=language or None,
        vad_filter=True,
        word_timestamps=False,
        beam_size=5,
        condition_on_previous_text=False,
    )
    out = []
    for seg in segments:
        text = (seg.text or "").strip()
        if not text:
            continue
        out.append(
            {
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "speaker": "unknown",
                "text": text,
            }
        )
    return {
        "language": getattr(info, "language", language) or language,
        "duration_sec": float(getattr(info, "duration", out[-1]["end"] if out else 0) or 0),
        "segments": out,
        "source": p.name,
    }


def transcribe_dual(
    system_path: str | Path,
    mic_path: str | Path | None = None,
    model_size: str = "small",
    language: str = "zh",
    device: str = "cpu",
    compute_type: str = "int8",
) -> dict:
    """双轨：system=对方，mic=我。时间轴以各自文件起点为准。"""
    from .transcript import merge_tracks

    system = transcribe_file(system_path, model_size, language, device, compute_type)
    if mic_path:
        mic = transcribe_file(mic_path, model_size, language, device, compute_type)
        merged = merge_tracks(system["segments"], mic["segments"])
        duration = max(system["duration_sec"], mic["duration_sec"], merged[-1]["end"] if merged else 0)
    else:
        merged = system["segments"]
        duration = system["duration_sec"]
    return {
        "language": language,
        "duration_sec": float(duration),
        "segments": merged,
        "source": " + ".join(filter(None, [Path(system_path).name, Path(mic_path).name if mic_path else None])),
    }


def save_transcript(path: str | Path, payload: dict) -> None:
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
