"""只重新转写 + 规则整理，不调用大模型。

用于人工先确认 02 归一化文档，确认后再单独生成 AI 复盘。
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from . import config, db, reports, store, transcript


ARCHIVE_NAMES = (
    "analysis.json",
    "metrics.json",
    "run.json",
    "status.json",
    "transcript.raw.json",
    "transcript.normalized.json",
)


def _pick_source(sess: store.Session) -> tuple[Path | None, Path | None]:
    source = sess.dir / "source"
    if not source.is_dir():
        return None, None
    files = [p for p in source.glob("*.wav") if p.is_file()]
    system = [p for p in files if ".system" in p.name]
    mic = [p for p in files if ".mic" in p.name]

    def best(items: list[Path]) -> Path | None:
        if not items:
            return None
        full = [p for p in items if p.stem.endswith(".full")]
        return max(full or items, key=lambda p: p.stat().st_size)

    return best(system), best(mic)


def archive_old(sess: store.Session) -> Path | None:
    """把旧的转写/报告移出活动目录，保留可追溯，不删除数据。"""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = sess.dir / "archive" / f"before_retranscribe_{stamp}"
    candidates = [p for name in ARCHIVE_NAMES for p in [sess.dir / name] if p.exists()]
    candidates += [p for p in sess.dir.glob("0*.md") if p.is_file()]
    candidates += [p for p in sess.dir.glob("0*.html") if p.is_file()]
    if not candidates:
        return None
    dest.mkdir(parents=True, exist_ok=True)
    for p in candidates:
        target = dest / p.name
        if target.exists():
            target = dest / f"{p.stem}_{stamp}{p.suffix}"
        shutil.move(str(p), str(target))
    return dest


def retranscribe_session(
    data_dir: str | Path | None,
    session_id: str,
    model_size: str | None = None,
    archive: bool = True,
) -> dict:
    from .transcribe import transcribe_dual

    sess = store.load(data_dir, session_id)
    system, mic = _pick_source(sess)
    if not system or not mic:
        raise ValueError("缺少 source 下的 system/mic 分轨 WAV，无法重新转写")

    archived = archive_old(sess) if archive else None
    store.set_status(sess, "transcribing", 10, "仅重新转写（不调用大模型）")
    try:
        raw = transcribe_dual(system, mic, model_size=model_size or config.DEFAULT_ASR_MODEL)
        transcript.save_json(sess.path("transcript.raw.json"), raw)
        norm_segments, norm_stats = transcript.normalize_segments(raw["segments"])
        transcript.save_json(
            sess.path("transcript.normalized.json"),
            {
                "language": raw.get("language", "zh"),
                "duration_sec": raw.get("duration_sec", 0),
                "segments": norm_segments,
                "normalization": "rules",
            },
        )
        store.set_status(sess, "normalizing", 80, "规则整理问答（尚未生成 AI 复盘）")
        sess.meta.update(
            {
                "duration_sec": round(float(raw.get("duration_sec") or 0), 1),
                "llm_used": False,
                "normalization": "rules",
                "report_mode": "transcript",
                "pending_review": True,
                "model": raw.get("model") or model_size or config.DEFAULT_ASR_MODEL,
                "retranscribed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
        )
        store.save_meta(sess)
        reports.write_draft_reports(sess.dir, sess.meta, raw["segments"], norm_segments, norm_stats)
        if archived:
            sess.meta["archived_old_transcript"] = str(archived.relative_to(sess.dir)).replace("\\", "/")
        store.save_meta(sess)
        store.set_status(sess, "transcribed", 100, "待人工确认 02 后再生成 AI 复盘")

        if sess.meta.get("interview_id"):
            with db.connect(db.db_path(data_dir)) as conn:
                db.init_db(conn)
                db.update_interview_status(conn, sess.meta["interview_id"], "transcribed")
        return {
            "session_id": sess.id,
            "model": sess.meta["model"],
            "segments": len(norm_segments),
            "duration_sec": sess.meta["duration_sec"],
            "term_replacements": norm_stats.get("term_replacements", 0),
            "archived": str(archived) if archived else "",
            "llm_used": False,
        }
    except Exception as exc:  # noqa: BLE001
        store.set_status(sess, "failed", 100, "重新转写失败", error=str(exc))
        raise
