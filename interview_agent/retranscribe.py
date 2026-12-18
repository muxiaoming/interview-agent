"""只重新转写 + 规则整理，不调用大模型。

用于人工先确认 02 归一化文档，确认后再单独生成 AI 复盘。
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from . import config, db, hallucination, reports, store, transcript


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
                "filtered_hallucinations": len(raw.get("filtered_hallucinations") or []),
                "retranscribed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
        )
        store.save_meta(sess)
        reports.write_draft_reports(
            sess.dir,
            sess.meta,
            raw["segments"],
            norm_segments,
            norm_stats,
            filtered_hallucinations=raw.get("filtered_hallucinations") or [],
        )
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


def reclean_session(data_dir: str | Path | None, session_id: str) -> dict:
    """不重新 ASR、不调用大模型：过滤已知幻觉并按最新词典重排 01/02。"""
    sess = store.load(data_dir, session_id)
    if sess.status.get("stage") in {"done", "analyzing", "reporting"}:
        raise ValueError("这场已有 AI 报告；重新整理会把状态退回待确认，请在页面先确认是否重来")
    raw_path = sess.path("transcript.raw.json")
    raw = json.loads(raw_path.read_text(encoding="utf-8-sig"))
    if isinstance(raw, list):
        raw = {"segments": raw}
    log_path = sess.path("transcript.filtered.json")
    existing_log: list[dict] = []
    if log_path.exists():
        try:
            existing_log = json.loads(log_path.read_text(encoding="utf-8")).get("segments") or []
        except Exception:  # noqa: BLE001
            existing_log = []
    cleaned, removed = transcript.remove_hallucinations(raw.get("segments", []))
    prior = list(raw.get("filtered_hallucinations") or existing_log)
    if len(existing_log) > len(prior):
        prior = list(existing_log)
    filtered = prior + removed
    raw["segments"] = cleaned
    raw["filtered_hallucinations"] = filtered
    transcript.save_json(raw_path, raw)
    transcript.save_json(
        sess.path("transcript.filtered.json"),
        {
            "count": len(filtered),
            "cleaned_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": "transcript.raw.json",
            "segments": filtered,
        },
    )
    norm_segments, norm_stats = transcript.normalize_segments(cleaned)
    transcript.save_json(
        sess.path("transcript.normalized.json"),
        {
            "language": raw.get("language", "zh"),
            "duration_sec": raw.get("duration_sec", 0),
            "segments": norm_segments,
            "normalization": "rules",
        },
    )
    sess.meta.update(
        {
            "llm_used": False,
            "normalization": "rules",
            "report_mode": "transcript",
            "pending_review": True,
            "filtered_hallucinations": len(filtered),
            "recleaned_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
    )
    store.save_meta(sess)
    reports.write_draft_reports(
        sess.dir,
        sess.meta,
        cleaned,
        norm_segments,
        norm_stats,
        filtered_hallucinations=filtered,
    )
    store.set_status(sess, "transcribed", 100, "待人工确认 02 后再生成 AI 复盘")
    if sess.meta.get("interview_id"):
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, sess.meta["interview_id"], "transcribed")
    return {
        "session_id": sess.id,
        "segments": len(norm_segments),
        "removed": len(removed),
        "filtered_total": len(filtered),
        "term_replacements": norm_stats.get("term_replacements", 0),
        "llm_used": False,
    }


def correct_session(data_dir: str | Path | None, session_id: str, force: bool = False) -> dict:
    """只调用 LLM 校正术语/明显 ASR 错字，不生成 AI 复盘报告。

    用于：人工确认 02 之前，先把明显的 PgSQL / RAG / Agent 等术语修好；
    不调用分析、不写 03–06，也不改音频和原始分段。
    """
    from . import glossary
    from . import profile
    from .llm import LLM
    from .termfix import apply_terms

    sess = store.load(data_dir, session_id)
    stage = sess.status.get("stage")
    if stage in {"analyzing", "reporting"}:
        raise ValueError("这场正在运行 AI 任务，请等它结束")
    if stage == "done" and not force:
        raise ValueError("这场已有 AI 报告；AI 校正会把状态退回待确认，请明确确认后重来")
    llm = LLM(enabled=True)
    llm.require()
    prof = profile.load(data_dir)
    context = profile.correction_context(prof, sess.meta)
    blocked = list(dict.fromkeys([*glossary.blocked(data_dir), *prof.get("blocked", [])]))
    extra_terms = list(dict.fromkeys([*glossary.terms(data_dir), *prof.get("terms", [])]))
    cache_path = sess.path("correction_cache.json")
    cache: dict = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}
    if not isinstance(cache, dict):
        cache = {}
    usage_before = dict(getattr(llm, "usage", {}) or {})

    raw_path = sess.path("transcript.raw.json")
    raw = json.loads(raw_path.read_text(encoding="utf-8-sig"))
    if isinstance(raw, list):
        raw = {"segments": raw}
    cleaned, removed = transcript.remove_hallucinations(raw.get("segments", []))
    prior_01 = sess.path("transcript.corrected.json")
    before_segments: list[dict] = list(cleaned)
    if prior_01.exists():
        try:
            before_segments = list(json.loads(prior_01.read_text(encoding="utf-8-sig")).get("segments") or [])
        except Exception:  # noqa: BLE001
            before_segments = list(cleaned)
    hallucination_stats: dict = {}
    if config.hallucination_audit_enabled():
        try:
            cleaned, audited_removed, hallucination_stats = hallucination.audit_segments(cleaned, llm)
            removed.extend(audited_removed)
        except Exception as exc:  # noqa: BLE001
            # 审计失败不能阻断人工校对；真实文本默认保留。
            hallucination_stats = {"error": str(exc)[:300]}
    transcript.save_json(sess.path("transcript.hallucination_audit.json"), hallucination_stats)
    prior = list(raw.get("filtered_hallucinations") or [])
    filtered = prior + removed
    raw["segments"] = cleaned
    raw["filtered_hallucinations"] = filtered
    transcript.save_json(raw_path, raw)
    transcript.save_json(
        sess.path("transcript.filtered.json"),
        {
            "count": len(filtered),
            "cleaned_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": "transcript.raw.json",
            "segments": filtered,
        },
    )

    # 先对逐段原始稿做术语/语义校正（不删口癖、不合并），这就是新的 01；
    # 然后才做口癖清理和问答合并生成 02。原始 ASR 仍在 transcript.raw.json。
    rules_segments: list[dict] = []
    rules_stats = {"term_replacements": 0}
    for seg in cleaned:
        text, st = apply_terms(str(seg["text"]))
        rules_segments.append({**seg, "text": text or seg["text"]})
        rules_stats["term_replacements"] += int(st.get("term_replacements", 0))

    corrected_first, llm_stats = transcript.correct_segments_llm(
        rules_segments,
        llm,
        extra_terms=extra_terms,
        context=context,
        blocked=blocked,
        cache=cache,
    )
    discovered = glossary.add_suggestions(
        data_dir, llm_stats.get("term_suggestions") or [], sess.id
    )
    # 第二遍只做复核：找第一遍之后仍残留的错误，尽量小改。
    corrected, audit_stats = transcript.correct_segments_llm(
        corrected_first,
        llm,
        extra_terms=extra_terms,
        audit=True,
        context=context,
        blocked=blocked,
        cache=cache,
    )
    discovered += glossary.add_suggestions(
        data_dir, audit_stats.get("term_suggestions") or [], sess.id
    )
    transcript.save_json(cache_path, cache)
    usage_after = dict(getattr(llm, "usage", {}) or {})
    token_stats = {
        key: max(0, int(usage_after.get(key, 0)) - int(usage_before.get(key, 0)))
        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
    }
    transcript.save_json(
        sess.path("transcript.corrected.json"),
        {
            "language": raw.get("language", "zh"),
            "duration_sec": raw.get("duration_sec", 0),
            "segments": corrected,
            "normalization": "rules+llm",
            "correction_passes": 2,
            "hallucination_audit": hallucination_stats,
            "filtered_hallucinations": filtered,
        },
    )
    norm_segments, norm_stats = transcript.normalize_segments(corrected)
    transcript.save_json(
        sess.path("transcript.normalized.json"),
        {
            "language": raw.get("language", "zh"),
            "duration_sec": raw.get("duration_sec", 0),
            "segments": norm_segments,
            "normalization": "rules+llm",
        },
    )
    stats = {
        **norm_stats,
        "llm_changed": int(llm_stats.get("llm_changed", 0)) + int(audit_stats.get("llm_changed", 0)),
        "llm_batches": int(llm_stats.get("llm_batches", 0)) + int(audit_stats.get("llm_batches", 0)),
        "term_replacements": int(rules_stats.get("term_replacements", 0)) + int(norm_stats.get("term_replacements", 0)),
        "cache_hits": int(llm_stats.get("cache_hits", 0)) + int(audit_stats.get("cache_hits", 0)),
    }
    correction_stats = {
        "api_batches": int(llm_stats.get("llm_batches", 0)) + int(audit_stats.get("llm_batches", 0)),
        "cache_hits": stats["cache_hits"],
        **token_stats,
    }
    sess.meta.update(
        {
            "llm_used": True,
            "normalization": "rules+llm",
            "report_mode": "transcript",
            "pending_review": True,
            "filtered_hallucinations": len(filtered),
            "correction_passes": 2,
            "glossary_new": len(discovered),
            "transcript_stats": stats,
            "correction_stats": correction_stats,
            "ai_corrected_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
    )
    # 已有 03–06 时不能假装它们是最新的：标为 stale，让用户确认后再重生成。
    from . import docmgr

    derived = ("03_问题与回答质量.md", "04_提升清单.md", "05_表达与状态分析.md", "06_综合复盘.md")
    has_reports = any((sess.dir / name).exists() for name in derived)
    sess.meta["reports_stale"] = has_reports
    sess.meta["confirmed_at"] = None
    store.save_meta(sess)
    docmgr.save_correction_changes(sess, before_segments, corrected, model=str(getattr(llm, "model", "") or ""))
    reports.write_draft_reports(
        sess.dir,
        sess.meta,
        corrected,
        norm_segments,
        stats,
        filtered_hallucinations=filtered,
        corrected=True,
    )
    store.set_status(sess, "transcribed", 100, "术语已用 AI 校正；请到“修改总览”通读确认，再生成 AI 复盘")
    if sess.meta.get("interview_id"):
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, sess.meta["interview_id"], "transcribed")
    # 让 AI 二审本场新出现的术语候选，减少人工审核；失败不阻断校正。
    try:
        from . import termreview

        before_review = dict(getattr(llm, "usage", {}) or {})
        review = termreview.review_candidates(data_dir, llm, session_id=sess.id)
        after_review = dict(getattr(llm, "usage", {}) or {})
        sess.meta["term_review"] = review
        sess.meta["term_review_tokens"] = {
            key: max(0, int(after_review.get(key, 0)) - int(before_review.get(key, 0)))
            for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        }
        store.save_meta(sess)
    except Exception as exc:  # noqa: BLE001
        sess.meta["term_review"] = {"error": str(exc)[:200]}
        store.save_meta(sess)
    return {
        "session_id": sess.id,
        "segments": len(norm_segments),
        "removed": len(removed),
        "filtered_total": len(filtered),
        "term_replacements": stats.get("term_replacements", 0),
        "llm_changed": stats.get("llm_changed", 0),
        "llm_batches": stats.get("llm_batches", 0),
        "glossary_new": len(discovered),
        "changes": len(docmgr.correction_changes(data_dir, sess.id).get("changes") or []),
        "llm_used": True,
    }
