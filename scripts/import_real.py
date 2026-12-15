"""Import the two real interviews into the six-table SQLite index.

This is intentionally read-only for audio: it scans existing WAV/JSON files,
writes rows into data/interviews.db, and never moves or deletes source audio.
Run after backing up data:

    .venv\\Scripts\\python.exe scripts\\import_real.py
"""
from __future__ import annotations

import argparse
import array
import json
import math
import sys
import wave
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from interview_agent import config, db  # noqa: E402

REAL_IDS = ("20261211_160325", "20261211_170253")


def wav_stats(path: Path) -> tuple[float, float, int, int]:
    """Return duration, RMS dBFS, sample rate, channels without loading whole file."""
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
    for p in files:
        suffix = p.name[len(f"{stem}.{kind}.") : -len(".wav")]
        if suffix == "full":
            full.append(p)
        elif suffix.isdigit():
            numbered.append((int(suffix), p))
    numbered.sort(key=lambda x: x[0])
    return [p for _, p in numbered] + full


def rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--db", default=None)
    args = parser.parse_args()

    data_root = Path(args.data_dir).expanduser().resolve() if args.data_dir else config.data_dir()
    raw = data_root / "raw"
    target_db = Path(args.db).expanduser().resolve() if args.db else data_root / "interviews.db"
    print(f"DATA  {data_root}")
    print(f"DB    {target_db}")

    with db.connect(target_db) as conn:
        db.init_db(conn)
        for stem in REAL_IDS:
            meta_path = raw / f"{stem}.json"
            if not meta_path.exists():
                raise SystemExit(f"missing metadata: {meta_path}")
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            system = [p for p in segment_files(raw, stem, "system") if ".full." not in p.name]
            mic = [p for p in segment_files(raw, stem, "mic") if ".full." not in p.name]
            system_full = [p for p in segment_files(raw, stem, "system") if ".full." in p.name]
            mic_full = [p for p in segment_files(raw, stem, "mic") if ".full." in p.name]
            if not system or not mic:
                raise SystemExit(f"{stem}: missing system/mic segments")
            if not system_full or not mic_full:
                raise SystemExit(f"{stem}: missing system/mic full files")

            created = meta.get("started_at") or datetime.now().astimezone().isoformat(timespec="seconds")
            db.upsert_interview(
                conn,
                {
                    "id": stem,
                    "created_at": created,
                    "company": "",
                    "role": "",
                    "round": "",
                    "status": "recorded",
                    "consent": 1 if meta.get("consent") else 0,
                    "duration_sec": float(meta.get("duration_sec") or 0),
                    "source_dir": rel(raw / stem, data_root),
                },
            )

            rows: list[dict] = []
            groups = [
                ("system", "interviewer", system, 0),
                ("mic", "candidate", mic, 0),
                ("full", "interviewer", system_full, 1),
                ("full", "candidate", mic_full, 1),
            ]
            for kind, role, files, derived in groups:
                for p in files:
                    duration, dbfs, rate, channels = wav_stats(p)
                    suffix = p.name[len(f"{stem}.{kind}.") : -len(".wav")]
                    rid = f"{stem}.{kind}.{suffix}"
                    rows.append(
                        {
                            "id": rid,
                            "interview_id": stem,
                            "kind": kind,
                            "role": role,
                            "path": rel(p, data_root),
                            "duration_sec": duration,
                            "rms_dbfs": dbfs,
                            "sample_rate": rate,
                            "channels": channels,
                            "derived": derived,
                        }
                    )
            db.replace_recordings(conn, stem, rows)
            print(f"{stem}: system={len(system)} mic={len(mic)} full={len(system_full) + len(mic_full)} rows={len(rows)}")

        report = db.verify(conn, data_root)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        got = report["counts"]
        if got["interviews"] != 2 or got["recordings"] != 22:
            raise SystemExit(f"unexpected counts: {got}; expected 2 interviews / 22 recordings")
        if report["missing_files"] or report["orphan_recordings"] or report["duplicate_paths"]:
            raise SystemExit("integrity check failed")
    print("OK: 2 real interviews, 22 recordings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
