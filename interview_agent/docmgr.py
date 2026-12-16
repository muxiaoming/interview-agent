"""文档工作流：01/02 人工编辑、从文本重建 AI 报告、软删除派生报告。"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from . import analyze, config, db, reports, store, transcript
from .llm import LLM

RAW_DOC = "01_原始转录.md"
NORM_DOC = "02_归一化转录.md"
DERIVED_DOCS = {
    "03_问题与回答质量.md",
    "04_提升清单.md",
    "05_表达与状态分析.md",
    "06_综合复盘.md",
}


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return data if isinstance(data, dict) else {"segments": data}


def _segments(sess: store.Session, name: str) -> list[dict]:
    if name == RAW_DOC:
        path = sess.path("transcript.corrected.json")
        if not path.exists():
            path = sess.path("transcript.raw.json")
        return list(_json(path).get("segments") or [])
    return list(_json(sess.path("transcript.normalized.json")).get("segments") or [])


def editable_segments(data_dir: str | Path | None, session_id: str, name: str) -> list[dict]:
    if name not in {RAW_DOC, NORM_DOC}:
        raise ValueError("只有 01/02 可以编辑")
    sess = store.load(data_dir, session_id)
    return _segments(sess, name)


def _filtered(sess: store.Session) -> list[dict]:
    for path in (sess.path("transcript.raw.json"), sess.path("transcript.corrected.json")):
        if path.exists():
            return list(_json(path).get("filtered_hallucinations") or [])
    return []


def _refresh_draft(sess: store.Session, corrected: bool) -> dict:
    corrected_path = sess.path("transcript.corrected.json")
    if corrected_path.exists():
        source = list(_json(corrected_path).get("segments") or [])
    else:
        source = list(_json(sess.path("transcript.raw.json")).get("segments") or [])
    norm = list(_json(sess.path("transcript.normalized.json")).get("segments") or [])
    stats = dict(sess.meta.get("transcript_stats") or {})
    return {
        "filtered": _filtered(sess),
        "stats": stats,
        "corrected": corrected,
    }


def save_segments(
    data_dir: str | Path | None,
    session_id: str,
    name: str,
    edits: list[dict],
) -> dict:
    """按行保存 01（修正稿）或 02（归一化稿），然后重建 01/02，不调用大模型。"""
    if name not in {RAW_DOC, NORM_DOC}:
        raise ValueError("只有 01/02 可以编辑")
    sess = store.load(data_dir, session_id)
    if name == RAW_DOC:
        source_path = sess.path("transcript.corrected.json")
        if not source_path.exists():
            source_path = sess.path("transcript.raw.json")
        payload = _json(source_path)
        segments = list(payload.get("segments") or [])
    else:
        payload = _json(sess.path("transcript.normalized.json"))
        segments = list(payload.get("segments") or [])
    if len(edits) != len(segments):
        raise ValueError("提交的分段数量与当前文档不一致，请刷新页面后重试")

    changed = 0
    for seg, edit in zip(segments, edits):
        new_text = str(edit.get("text") or "").strip()
        new_speaker = str(edit.get("speaker") or seg.get("speaker") or "unknown")
        if new_speaker not in {"interviewer", "candidate", "unknown"}:
            new_speaker = seg.get("speaker") or "unknown"
        if new_text and (new_text != seg.get("text") or new_speaker != seg.get("speaker")):
            seg["text"] = new_text
            seg["speaker"] = new_speaker
            changed += 1

    if name == RAW_DOC:
        source_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        norm_segments, _created = transcript.normalize_segments(segments)
        transcript.save_json(
            sess.path("transcript.normalized.json"),
            {
                "language": payload.get("language", "zh"),
                "duration_sec": payload.get("duration_sec", 0),
                "segments": norm_segments,
                "normalization": "manual+rules",
            },
        )
        sess.meta["normalization"] = "manual+rules"
    else:
        sess.path("transcript.normalized.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        sess.meta["normalization"] = "manual"

    has_reports = any((sess.dir / d).exists() for d in DERIVED_DOCS)
    sess.meta.update(
        {
            "pending_review": True,
            "reports_stale": has_reports,
            "edited_at": _now(),
        }
    )
    store.save_meta(sess)
    info = _refresh_draft(sess, corrected=(sess.path("transcript.corrected.json").exists()))
    reports.write_draft_reports(
        sess.dir,
        sess.meta,
        _segments(sess, RAW_DOC),
        _segments(sess, NORM_DOC),
        info["stats"],
        filtered_hallucinations=info["filtered"],
        corrected=info["corrected"],
    )
    return {"session_id": sess.id, "changed": changed, "reports_stale": has_reports}


def delete_doc(data_dir: str | Path | None, session_id: str, name: str) -> str:
    """把 03–06 派生报告移到 archive/trash_*，不碰 01/02 和音频。"""
    if name not in DERIVED_DOCS:
        raise ValueError("只能删除 03–06 复盘报告；01/02 是源稿，请用编辑或重新转写")
    sess = store.load(data_dir, session_id)
    md = sess.dir / name
    if not md.is_file():
        raise FileNotFoundError(name)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = sess.dir / "archive" / f"trash_{stamp}"
    dest.mkdir(parents=True, exist_ok=True)
    for p in (md, md.with_suffix(".html")):
        if p.exists():
            shutil.move(str(p), str(dest / p.name))
    return str(dest.relative_to(sess.dir)).replace("\\", "/")


def _audio_path(sess: store.Session) -> str | None:
    for pattern in ("source/*.full.wav", "audio/mixed.wav", "source/*.wav"):
        files = sorted(sess.dir.glob(pattern))
        if files:
            return str(files[0])
    return None


def regenerate_reports(data_dir: str | Path | None, session_id: str) -> dict:
    """用当前 01/02 重新生成 AI 分析/报告，不重新转写、不调用 ASR。"""
    sess = store.load(data_dir, session_id)
    raw = _segments(sess, RAW_DOC)
    norm = _segments(sess, NORM_DOC)
    if not raw or not norm:
        raise ValueError("缺少 01/02 文本，无法重新生成报告")
    llm = LLM(enabled=True)
    llm.require()
    try:
        store.set_status(sess, "analyzing", 20, "根据当前 01/02 重新生成 AI 报告（不重转写）")
        analysis, agg = analyze.build_analysis(
            sess.id,
            raw,
            norm,
            llm=llm,
            audio_path=_audio_path(sess),
            strict=True,
        )
        analysis["llm_used"] = True
        analysis["filtered_hallucinations"] = _filtered(sess)
        analysis["corrected"] = sess.path("transcript.corrected.json").exists()
        transcript.save_json(sess.path("analysis.json"), analysis)
        transcript.save_json(
            sess.path("metrics.json"),
            {
                "aggregate": agg,
                "answers": [{"id": q["id"], "metrics": q["metrics"]} for q in analysis.get("questions", [])],
            },
        )
        sess.meta.update(
            {
                "llm_used": True,
                "report_mode": "ai",
                "pending_review": False,
                "reports_stale": False,
                "regenerated_at": _now(),
            }
        )
        store.save_meta(sess)
        store.set_status(sess, "reporting", 85, "写入 01–06 报告")
        files = reports.write_session_reports(
            sess.dir,
            sess.meta,
            raw,
            norm,
            dict(sess.meta.get("transcript_stats") or {}),
            analysis,
            agg,
        )
        store.set_status(sess, "done", 100, "报告已从当前文本重新生成")
        if sess.meta.get("interview_id"):
            with db.connect(db.db_path(data_dir)) as conn:
                db.init_db(conn)
                db.update_interview_status(conn, sess.meta["interview_id"], "done")
        return {"session_id": sess.id, "reports": [p.name for p in files], "llm": llm.describe()}
    except Exception as exc:  # noqa: BLE001
        store.set_status(sess, "failed", 100, "重新生成报告失败", error=str(exc))
        raise
