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
CORRECTION_DIFF = "correction_changes.json"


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
    """按行保存 01 或 02；另一份文档同步同一段文本，不调用大模型。"""
    if name not in {RAW_DOC, NORM_DOC}:
        raise ValueError("只有 01/02 可以编辑")
    sess = store.load(data_dir, session_id)
    corrected_path = sess.path("transcript.corrected.json")
    raw_path = sess.path("transcript.raw.json")
    source_path = corrected_path if corrected_path.exists() else raw_path
    corrected_payload = _json(source_path)
    normalized_path = sess.path("transcript.normalized.json")
    if normalized_path.exists():
        normalized_payload = _json(normalized_path)
    else:
        normalized_payload = {
            "segments": [dict(s) for s in (corrected_payload.get("segments") or [])],
            "language": corrected_payload.get("language", "zh"),
            "duration_sec": corrected_payload.get("duration_sec", 0),
            "stats": {},
        }
    corrected = list(corrected_payload.get("segments") or [])
    normalized = list(normalized_payload.get("segments") or [])
    if len(corrected) != len(normalized):
        raise ValueError(
            "01 与 02 的分段数不一致，暂时不能双向同步。请先在首页重新运行“只转写”或重排 01/02，"
            "再刷新本页编辑。"
        )
    segments = corrected if name == RAW_DOC else normalized
    if len(edits) != len(segments):
        raise ValueError("提交的分段数量与当前文档不一致，请刷新页面后重试")

    changed = 0
    user_terms: list[tuple[str, str]] = []
    for seg, other, edit in zip(segments, normalized if name == RAW_DOC else corrected, edits):
        new_text = str(edit.get("text") or "").strip()
        new_speaker = str(edit.get("speaker") or seg.get("speaker") or "unknown")
        if new_speaker not in {"interviewer", "candidate", "unknown"}:
            new_speaker = seg.get("speaker") or "unknown"
        if new_text and (new_text != seg.get("text") or new_speaker != seg.get("speaker")):
            if new_text != seg.get("text"):
                pair = _term_edit(str(seg.get("text") or ""), new_text)
                if pair:
                    user_terms.append(pair)
            for target in (seg, other):
                target["text"] = new_text
                target["speaker"] = new_speaker
            changed += 1

    corrected_payload["segments"] = corrected
    normalized_payload["segments"] = normalized
    corrected_payload.setdefault("language", normalized_payload.get("language", "zh"))
    corrected_payload.setdefault("duration_sec", normalized_payload.get("duration_sec", 0))
    # 01/02 都会落盘；编辑任意一份，另一份的同一段同步。
    transcript.save_json(corrected_path, corrected_payload)
    transcript.save_json(sess.path("transcript.normalized.json"), normalized_payload)
    sess.meta["normalization"] = "manual"

    has_reports = any((sess.dir / d).exists() for d in DERIVED_DOCS)
    sess.meta.update(
        {
            "pending_review": True,
            "reports_stale": has_reports,
            "edited_at": _now(),
            "confirmed_at": None,
        }
    )
    store.save_meta(sess)
    if user_terms:
        from . import glossary

        for wrong, right in user_terms:
            glossary.add_manual(data_dir, wrong, right)
    info = _refresh_draft(sess, corrected=True)
    reports.write_draft_reports(
        sess.dir,
        sess.meta,
        _segments(sess, RAW_DOC),
        _segments(sess, NORM_DOC),
        info["stats"],
        filtered_hallucinations=info["filtered"],
        corrected=info["corrected"],
    )
    store.set_status(sess, "transcribed", 100, "文本已人工修改，待确认；旧 AI 报告已过期")
    if sess.meta.get("interview_id"):
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, sess.meta["interview_id"], "transcribed")
    return {"session_id": sess.id, "changed": changed, "reports_stale": has_reports}


def _term_edit(old: str, new: str) -> tuple[str, str] | None:
    """只把“单处短词替换”的人工修改沉淀为术语，不记录整句改写。"""
    import difflib

    matcher = difflib.SequenceMatcher(None, old, new)
    edits = [op for op in matcher.get_opcodes() if op[0] != "equal"]
    if len(edits) != 1 or edits[0][0] != "replace":
        return None
    _, a1, a2, b1, b2 = edits[0]
    wrong = old[a1:a2].strip()
    right = new[b1:b2].strip()
    if not (2 <= len(wrong) <= 30 and 2 <= len(right) <= 30):
        return None
    if wrong.lower() == right.lower():
        return None
    return wrong, right


def _start_of(seg: dict) -> float:
    try:
        return float(seg.get("start") or 0)
    except (TypeError, ValueError):
        return 0.0


def _changed_segments(before: list[dict], after: list[dict]) -> list[dict]:
    """找出 AI 校正前后的文本差异；按顺序或时间/说话人匹配，容忍分段漂移。"""
    pairs: list[tuple[int | None, int]] = []
    if len(before) == len(after):
        pairs = [(i, i) for i in range(len(after))]
    else:
        used: set[int] = set()
        for j, a in enumerate(after):
            best: tuple[float, int] | None = None
            for i, b in enumerate(before):
                if i in used or b.get("speaker") != a.get("speaker"):
                    continue
                delta = abs(_start_of(a) - _start_of(b))
                if delta <= 3.0 and (best is None or delta < best[0]):
                    best = (delta, i)
            if best is None:
                pairs.append((None, j))
            else:
                used.add(best[1])
                pairs.append((best[1], j))
    changes: list[dict] = []
    for i, j in pairs:
        old = str(before[i].get("text") or "") if i is not None else ""
        new = str(after[j].get("text") or "")
        if old == new:
            continue
        changes.append(
            {
                "index": j,
                "start": _start_of(after[j]),
                "speaker": after[j].get("speaker") or "unknown",
                "before": old,
                "after": new,
            }
        )
    return changes


def save_correction_changes(
    sess: store.Session,
    before: list[dict],
    after: list[dict],
    model: str = "",
) -> dict:
    changes = _changed_segments(before, after)
    payload = {
        "created_at": _now(),
        "count": len(changes),
        "model": model,
        "before_segments": len(before),
        "after_segments": len(after),
        "changes": changes,
    }
    sess.path(CORRECTION_DIFF).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    sess.meta["correction_change_count"] = len(changes)
    sess.meta["correction_changed_at"] = payload["created_at"]
    store.save_meta(sess)
    return payload


def correction_changes(data_dir: str | Path | None, session_id: str) -> dict:
    sess = store.load(data_dir, session_id)
    p = sess.path(CORRECTION_DIFF)
    if not p.exists():
        return {"count": 0, "changes": []}
    try:
        return _json(p)
    except Exception:  # noqa: BLE001
        return {"count": 0, "changes": []}


def delete_recording(data_dir: str | Path | None, name: str, confirm_name: str) -> dict:
    """删除一组原始录音和由它生成的会话；必须先输入完整录音编号二次确认。

    文件移到 data/trash/，不直接永久抹掉；数据库里的面试索引一并删除。
    """
    if not name or Path(name).name != name or "/" in name or "\\" in name:
        raise ValueError("非法录音编号")
    if str(confirm_name or "").strip() != name:
        raise ValueError("确认编号不一致，未删除")
    data_root = config.data_dir(data_dir)
    raw = data_root / "raw"
    files = [p for p in raw.glob(f"{name}.*") if p.is_file()] if raw.exists() else []
    if not files:
        raise FileNotFoundError("录音不存在")
    linked = []
    for sess in store.list_sessions(data_dir):
        source = str(sess.meta.get("source_name") or "")
        iid = str(sess.meta.get("interview_id") or "")
        if iid == name or source.startswith(f"{name}."):
            linked.append(sess)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    trash = data_root / "trash" / f"{stamp}_{name}"
    (trash / "raw").mkdir(parents=True, exist_ok=True)
    for p in files:
        shutil.move(str(p), str(trash / "raw" / p.name))
    session_dir = trash / "sessions"
    session_dir.mkdir(parents=True, exist_ok=True)
    for sess in linked:
        shutil.move(str(sess.dir), str(session_dir / sess.id))
    interview_ids = {name} | {str(s.meta.get("interview_id") or "") for s in linked}
    interview_ids.discard("")
    with db.connect(db.db_path(data_dir)) as conn:
        db.init_db(conn)
        for iid in interview_ids:
            conn.execute("DELETE FROM memories WHERE interview_id = ?", (iid,))
            conn.execute("DELETE FROM interviews WHERE id = ?", (iid,))
    return {
        "name": name,
        "files": len(files),
        "sessions": [s.id for s in linked],
        "trash": str(trash.relative_to(data_root)).replace("\\", "/"),
    }


def run_ai_correction(data_dir: str | Path | None, session_id: str, force: bool = True) -> dict:
    """调用 AI 术语校正，保留差异供人工通读确认。"""
    from . import retranscribe

    return retranscribe.correct_session(data_dir, session_id, force=force)


def rebuild_normalized_from_corrected(data_dir: str | Path | None, session_id: str) -> dict:
    """修复旧会话：01 校正稿和 02 分段数不一致时，用当前 01 重建 02。"""
    sess = store.load(data_dir, session_id)
    corrected_path = sess.path("transcript.corrected.json")
    if not corrected_path.exists():
        raise FileNotFoundError("缺少 01 校正稿，请先重新转写/校正")
    corrected_payload = _json(corrected_path)
    corrected = list(corrected_payload.get("segments") or [])
    normalized, stats = transcript.normalize_segments(corrected)
    norm_path = sess.path("transcript.normalized.json")
    norm_payload = _json(norm_path) if norm_path.exists() else {}
    norm_payload.update(
        {
            "segments": normalized,
            "language": corrected_payload.get("language", norm_payload.get("language", "zh")),
            "duration_sec": corrected_payload.get("duration_sec", norm_payload.get("duration_sec", 0)),
            "normalization": sess.meta.get("normalization", "rules+llm"),
            "stats": stats,
        }
    )
    transcript.save_json(norm_path, norm_payload)
    raw_path = sess.path("transcript.raw.json")
    raw_payload = _json(raw_path) if raw_path.exists() else {}
    filtered = list(raw_payload.get("filtered_hallucinations") or [])
    merged_stats = {**stats, **(sess.meta.get("transcript_stats") or {})}
    reports.write_draft_reports(
        sess.dir,
        sess.meta,
        corrected,
        normalized,
        merged_stats,
        filtered_hallucinations=filtered,
        corrected=True,
    )
    sess.meta.update(
        {
            "pending_review": True,
            "reports_stale": any((sess.dir / d).exists() for d in DERIVED_DOCS),
            "confirmed_at": None,
            "rebuilt_at": _now(),
        }
    )
    store.save_meta(sess)
    store.set_status(sess, "transcribed", 100, "已按当前 01 重建 02，请人工通读确认")
    if sess.meta.get("interview_id"):
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, sess.meta["interview_id"], "transcribed")
    return {"session_id": sess.id, "corrected": len(corrected), "normalized": len(normalized)}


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
