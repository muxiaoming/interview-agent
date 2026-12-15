"""把 data/raw 里的一次双轨录音登记成一场面试。

只读音频，只写 SQLite；不移动、不删除任何 WAV。
"""
from __future__ import annotations

import array
import json
import math
import wave
from datetime import datetime
from pathlib import Path

from . import config, db


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def wav_stats(path: Path) -> tuple[float, float, int, int]:
    with wave.open(str(path), "rb") as reader:
        channels = reader.getnchannels()
        width = reader.getsampwidth()
        rate = reader.getframerate()
        frames = reader.getnframes()
        if width != 2:
            raise ValueError(f"expects 16-bit PCM WAV: {path}")
        total = 0
        count = 0
        while True:
            raw = reader.readframes(65536)
            if not raw:
                break
            data = array.array("h")
            data.frombytes(raw)
            total += sum(x * x for x in data)
            count += len(data)
    duration = frames / float(rate) if rate else 0.0
    rms = math.sqrt(total / count) if count else 0.0
    dbfs = 20.0 * math.log10(rms / 32768.0) if rms > 0 else -120.0
    return round(duration, 3), round(dbfs, 1), rate, channels


def segment_files(raw: Path, stem: str, kind: str) -> list[Path]:
    files = sorted(raw.glob(f"{stem}.{kind}.*.wav"))
    numbered: list[tuple[int, Path]] = []
    full: list[Path] = []
    for path in files:
        suffix = path.name[len(f"{stem}.{kind}.") : -len(".wav")]
        if suffix == "full":
            full.append(path)
        elif suffix.isdigit():
            numbered.append((int(suffix), path))
    numbered.sort(key=lambda item: item[0])
    return [path for _, path in numbered] + full


def ensure_full(raw: Path, stem: str, kind: str) -> list[Path]:
    """没有 full 文件时，用编号分段按顺序拼一个 full，方便试听/入库。"""
    full = raw / f"{stem}.{kind}.full.wav"
    if full.exists() and full.stat().st_size > 0:
        return [full]
    parts = [p for p in segment_files(raw, stem, kind) if ".full." not in p.name]
    if not parts:
        return []
    with wave.open(str(parts[0]), "rb") as first:
        params = first.getparams()
    with wave.open(str(full), "wb") as out:
        out.setparams(params)
        for part in parts:
            with wave.open(str(part), "rb") as reader:
                if (
                    reader.getnchannels() != params.nchannels
                    or reader.getsampwidth() != params.sampwidth
                    or reader.getframerate() != params.framerate
                ):
                    raise ValueError(f"分段格式不一致，无法拼接：{part}")
                while True:
                    chunk = reader.readframes(65536)
                    if not chunk:
                        break
                    out.writeframes(chunk)
    return [full]


def import_recording(
    data_dir: str | Path | None,
    stem: str,
    company: str = "",
    role: str = "",
    round_: str = "",
) -> dict:
    data_root = Path(data_dir).expanduser().resolve() if data_dir else config.data_dir()
    raw = config.raw_dir(data_root)
    meta_path = raw / f"{stem}.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    system = [p for p in segment_files(raw, stem, "system") if ".full." not in p.name]
    mic = [p for p in segment_files(raw, stem, "mic") if ".full." not in p.name]
    system_full = ensure_full(raw, stem, "system")
    mic_full = ensure_full(raw, stem, "mic")
    if not system or not mic or not system_full or not mic_full:
        raise ValueError("缺少 system/mic 的分段或 full 文件")

    created = meta.get("started_at") or datetime.now().astimezone().isoformat(timespec="seconds")
    duration = float(meta.get("duration_sec") or 0)
    company = company.strip() or str(meta.get("company") or "")
    role = role.strip() or str(meta.get("role") or "")
    round_ = round_.strip() or str(meta.get("round") or "")
    rows: list[dict] = []
    groups = [
        ("system", "interviewer", system, 0),
        ("mic", "candidate", mic, 0),
        ("full", "interviewer", system_full, 1),
        ("full", "candidate", mic_full, 1),
    ]
    for kind, speaker, files, derived in groups:
        for path in files:
            seconds, dbfs, rate, channels = wav_stats(path)
            duration = max(duration, seconds if kind == "full" else 0)
            suffix = path.name[len(f"{stem}.{kind}.") : -len(".wav")]
            rows.append(
                {
                    "id": f"{stem}.{kind}.{suffix}",
                    "interview_id": stem,
                    "kind": kind,
                    "role": speaker,
                    "path": _rel(path, data_root),
                    "duration_sec": seconds,
                    "rms_dbfs": dbfs,
                    "sample_rate": rate,
                    "channels": channels,
                    "derived": derived,
                }
            )

    with db.connect(db.db_path(data_root)) as conn:
        db.init_db(conn)
        db.upsert_interview(
            conn,
            {
                "id": stem,
                "created_at": created,
                "company": company.strip(),
                "role": role.strip(),
                "round": round_.strip(),
                "status": "recorded",
                "consent": 1 if meta.get("consent") else 0,
                "duration_sec": duration,
                "source_dir": _rel(raw / stem, data_root),
            },
        )
        db.replace_recordings(conn, stem, rows)
    return {
        "id": stem,
        "system": len(system),
        "mic": len(mic),
        "full": len(system_full) + len(mic_full),
        "recordings": len(rows),
        "duration_sec": duration,
    }
