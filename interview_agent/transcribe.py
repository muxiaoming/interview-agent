"""语音转写（可选依赖 faster-whisper）。

默认不安装；安装后支持 m4a/mp3/wav/mp4 等，双轨文件分别转写。
"""
from __future__ import annotations

import ctypes
import json
import os
import site
import sys
from pathlib import Path

from . import config

# 默认把 HF 模型缓存放到项目内，避免 Windows 用户目录/.cache 不可写时下载失败。
# 用 .hf-cache2：旧 .hf-cache 在受管环境里曾被写坏且无法删除，保留不动。
_HF_CACHE = Path(__file__).resolve().parent.parent / ".hf-cache2"
os.environ.setdefault("HF_HOME", str(_HF_CACHE))
os.environ.setdefault("HF_HUB_CACHE", str(_HF_CACHE / "hub"))
# Windows + Xet 后端偶发 "CAS Client Error / error decoding response body"。
# 关掉 Xet，回退到普通 HTTP 下载；同时避免无 Developer Mode 时的符号链接警告。
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

_DLL_HANDLES: list = []


def _add_nvidia_dll_dirs() -> None:
    """把 nvidia-* wheel 里的 CUDA DLL 目录加入 Windows 搜索路径。"""
    if os.name != "nt":
        return
    bases: list[Path] = []
    try:
        bases.extend(Path(p) / "nvidia" for p in site.getsitepackages())
    except Exception:
        pass
    bases.append(Path(sys.prefix) / "Lib" / "site-packages" / "nvidia")
    for base in bases:
        if not base.is_dir():
            continue
        for sub in ("cublas/bin", "cudnn/bin", "cuda_nvrtc/bin"):
            d = base / sub
            if not d.is_dir():
                continue
            try:
                _DLL_HANDLES.append(os.add_dll_directory(str(d)))
            except Exception:
                pass
            os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")


def _cuda_libs_available() -> bool:
    if os.name != "nt":
        return True
    _add_nvidia_dll_dirs()
    try:
        ctypes.WinDLL("cublas64_12.dll")
        ctypes.WinDLL("cudnn_ops64_9.dll")
        return True
    except OSError:
        return False


def resolve_device(device: str | None = None, compute_type: str | None = None) -> tuple[str, str]:
    """auto：有 CUDA 设备且 cublas/cudnn 可加载才用 GPU，否则 CPU。"""
    requested = (device or os.environ.get("INTERVIEW_ASR_DEVICE") or "auto").strip().lower()
    auto = requested == "auto"
    chosen = "cpu" if auto else requested
    if auto:
        try:
            _add_nvidia_dll_dirs()
            import ctranslate2

            if ctranslate2.get_cuda_device_count() > 0 and _cuda_libs_available():
                chosen = "cuda"
        except Exception:
            chosen = "cpu"
    if not compute_type:
        compute_type = os.environ.get("INTERVIEW_ASR_COMPUTE") or (
            "int8_float16" if chosen == "cuda" else "int8"
        )
    return chosen, compute_type


def _model_source(model_size: str) -> str:
    """优先用 data/models/faster-whisper-<name> 的本地模型。"""
    p = Path(model_size)
    if p.is_dir():
        return str(p)
    local = config.ROOT / "data" / "models" / f"faster-whisper-{model_size}"
    if (local / "model.bin").exists():
        return str(local)
    return model_size


def _segment_bounds(seg, words: list) -> tuple[float, float]:
    start = float(getattr(seg, "start", 0.0) or 0.0)
    end = float(getattr(seg, "end", start) or start)
    if words:
        try:
            start = float(words[0].start)
            end = float(words[-1].end)
        except Exception:
            pass
    if end <= start:
        end = start + 0.5
    return round(max(0.0, start), 3), round(end, 3)


def _run_once(
    p: Path,
    model_size: str,
    language: str,
    device: str,
    compute_type: str,
) -> tuple[list[dict], object]:
    from faster_whisper import WhisperModel

    model = WhisperModel(_model_source(model_size), device=device, compute_type=compute_type)
    segments, info = model.transcribe(
        str(p),
        language=language or None,
        hotwords=config.hotwords(),
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200},
        word_timestamps=True,
        beam_size=5,
        condition_on_previous_text=False,
        no_speech_threshold=0.6,
        log_prob_threshold=-1.0,
        compression_ratio_threshold=2.4,
        hallucination_silence_threshold=2.0,
    )
    out = []
    for seg in segments:
        text = (seg.text or "").strip()
        if not text:
            continue
        words = list(getattr(seg, "words", None) or [])
        start, end = _segment_bounds(seg, words)
        out.append(
            {
                "start": start,
                "end": end,
                "speaker": "unknown",
                "text": text,
                "avg_logprob": _optional_float(seg, "avg_logprob"),
                "no_speech_prob": _optional_float(seg, "no_speech_prob"),
                "compression_ratio": _optional_float(seg, "compression_ratio"),
                "temperature": _optional_float(seg, "temperature"),
            }
        )
    return out, info


def _optional_float(seg: object, name: str) -> float | None:
    value = getattr(seg, name, None)
    if value is None:
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def transcribe_file(
    path: str | Path,
    model_size: str | None = None,
    language: str = "zh",
    device: str | None = None,
    compute_type: str | None = None,
) -> dict:
    try:
        from faster_whisper import WhisperModel
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "缺少 faster-whisper。安装：pip install faster-whisper\n"
            "或先把手机录音转成 JSON/文本再 ingest。"
        ) from exc

    p = Path(path)
    model_size = model_size or config.DEFAULT_ASR_MODEL
    requested_device = device
    device, compute_type = resolve_device(device, compute_type)
    try:
        out, info = _run_once(p, model_size, language, device, compute_type)
    except Exception:
        if device == "cuda" and requested_device in (None, "", "auto"):
            device, compute_type = "cpu", "int8"
            out, info = _run_once(p, model_size, language, device, compute_type)
        else:
            raise
    from .transcript import remove_hallucinations

    out, filtered = remove_hallucinations(out)
    return {
        "language": getattr(info, "language", language) or language,
        "duration_sec": float(getattr(info, "duration", out[-1]["end"] if out else 0) or 0),
        "segments": out,
        "filtered_hallucinations": filtered,
        "source": p.name,
        "model": model_size,
        "device": device,
        "compute_type": compute_type,
    }


def transcribe_dual(
    system_path: str | Path,
    mic_path: str | Path | None = None,
    model_size: str | None = None,
    language: str = "zh",
    device: str | None = None,
    compute_type: str | None = None,
) -> dict:
    """双轨：system=对方，mic=我。时间轴以各自文件起点为准。"""
    from .transcript import merge_tracks

    system = transcribe_file(system_path, model_size, language, device, compute_type)
    if mic_path:
        mic = transcribe_file(mic_path, model_size, language, device, compute_type)
        track_stats: dict = {}
        merged = merge_tracks(system["segments"], mic["segments"], stats=track_stats)
        duration = max(system["duration_sec"], mic["duration_sec"], merged[-1]["end"] if merged else 0)
        filtered = (system.get("filtered_hallucinations") or []) + (mic.get("filtered_hallucinations") or [])
    else:
        merged = system["segments"]
        duration = system["duration_sec"]
        track_stats = {}
        filtered = system.get("filtered_hallucinations") or []
    return {
        "language": language,
        "duration_sec": float(duration),
        "segments": merged,
        "filtered_hallucinations": filtered,
        "source": " + ".join(filter(None, [Path(system_path).name, Path(mic_path).name if mic_path else None])),
        "model": system.get("model", model_size),
        "device": system.get("device", device),
        "compute_type": system.get("compute_type", compute_type),
        "track_stats": track_stats,
    }


def save_transcript(path: str | Path, payload: dict) -> None:
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
