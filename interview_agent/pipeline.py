"""流水线编排：转写/读取 → 归一化 → 指标 → 分析 → 报告。"""
from __future__ import annotations

import shutil
import traceback
from pathlib import Path

from . import analyze, config, reports, store, transcript
from .llm import LLM, LLMError


def _copy_source(sess: store.Session, path: str | Path | None) -> Path | None:
    if not path:
        return None
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(src)
    if sess.dir in src.parents:
        return src
    dst_dir = sess.dir / "source"
    dst_dir.mkdir(exist_ok=True)
    dst = dst_dir / src.name
    if dst.resolve() != src.resolve():
        shutil.copy2(src, dst)
    return dst


def ingest(
    path: str | Path | None = None,
    system_track: str | Path | None = None,
    mic_track: str | Path | None = None,
    company: str = "",
    role: str = "",
    round_: str = "",
    data_dir: str | Path | None = None,
    use_llm: bool = True,
    session_id: str | None = None,
    model_size: str | None = None,
    language: str = "zh",
    split_audio: bool = False,
) -> store.Session:
    mode = config.report_mode()
    strict = mode == "ai"
    if strict and not use_llm:
        raise LLMError("当前是 AI 报告模式，不能使用 --no-llm；如只需规则调试，请设置 INTERVIEW_REPORT_MODE=rules")
    llm = LLM(enabled=True) if strict else LLM(enabled=False)
    if strict:
        llm.require()

    if session_id:
        sess = store.load(data_dir, session_id)
        sess.meta.update({"company": company or sess.meta.get("company", ""), "role": role or sess.meta.get("role", ""), "round": round_ or sess.meta.get("round", "")})
    else:
        source_name = Path(system_track or path or "recording").name
        sess = store.create(data_dir, company=company, role=role, round_=round_, source_name=source_name)

    try:
        store.set_status(sess, "transcribing", 10, "读取/转写音频")
        audio_path: Path | None = None
        source_paths: list[Path] = []
        split_info: dict | None = None

        if system_track or mic_track:
            from .transcribe import transcribe_dual

            sys_copy = _copy_source(sess, system_track)
            mic_copy = _copy_source(sess, mic_track)
            source_paths = [p for p in (sys_copy, mic_copy) if p]
            if not sys_copy:
                raise ValueError("双轨模式缺少 system track")
            data = transcribe_dual(sys_copy, mic_copy, model_size=model_size, language=language)
            audio_path = mic_copy or sys_copy
        else:
            if not path:
                raise ValueError("需要 path 或 system_track")
            src = _copy_source(sess, path)
            source_paths = [src] if src else []
            if src.suffix.lower() in {".json", ".txt", ".md"}:
                data = transcript.load_transcript(src)
            else:
                from .transcribe import transcribe_file

                data = transcribe_file(src, model_size=model_size, language=language)
                # 单文件（手机录音）没有分轨信息：按疑问句/交替启发式补说话人，
                # 否则后续问答与会话指标全部落到 unknown。
                if any(s.get("speaker") == "unknown" for s in data.get("segments", [])):
                    data["segments"] = transcript.infer_unknown_speakers(data["segments"])
                audio_path = src

        if not data.get("segments"):
            raise ValueError("没有可分析的转写内容")

        data["source"] = sess.meta.get("source_name") or data.get("source", "")
        transcript.save_json(sess.path("transcript.raw.json"), data)
        sess.meta["duration_sec"] = round(float(data.get("duration_sec") or 0), 1)
        store.save_meta(sess)

        if split_audio:
            if system_track or mic_track:
                raise ValueError("双轨录音本身已经是分轨，不需要 --split")
            if not audio_path or audio_path.suffix.lower() in {".json", ".txt", ".md"}:
                raise ValueError("--split 需要音频文件（m4a/wav/mp3 等）")
            from .split_audio import split_single_track

            split_info = split_single_track(
                audio_path,
                data["segments"],
                sess.dir / "audio",
            )
            transcript.save_json(sess.path("speakers.json"), split_info)
            sess.meta["split_audio"] = "speakers.json"
            store.save_meta(sess)

        store.set_status(sess, "normalizing", 35, "清洗口癖与重复")
        norm_segments, norm_stats = transcript.normalize_segments(data["segments"])
        norm_method = "rules"
        if strict and config.ai_correction_enabled():
            try:
                norm_segments, llm_stats = transcript.normalize_segments_llm(norm_segments, llm)
                norm_stats.update(llm_stats)
                norm_method = "rules+llm"
            except Exception as exc:  # noqa: BLE001
                raise LLMError(f"AI 校正失败：{exc}") from exc
        transcript.save_json(
            sess.path("transcript.normalized.json"),
            {
                "language": data.get("language", "zh"),
                "duration_sec": data.get("duration_sec", 0),
                "segments": norm_segments,
                "normalization": norm_method,
            },
        )

        store.set_status(sess, "analyzing", 55, "分析问答、流利度与紧张信号")
        analysis, agg = analyze.build_analysis(
            sess.id,
            data["segments"],
            norm_segments,
            llm=llm,
            audio_path=str(audio_path) if audio_path and audio_path.suffix.lower() not in {".json", ".txt", ".md"} else None,
            strict=strict,
        )
        analysis["llm_used"] = bool(analysis.get("llm_used"))
        transcript.save_json(sess.path("analysis.json"), analysis)
        transcript.save_json(
            sess.path("metrics.json"),
            {"aggregate": agg, "answers": [{"id": q["id"], "metrics": q["metrics"]} for q in analysis["questions"]]},
        )
        sess.meta["llm_used"] = analysis["llm_used"]
        sess.meta["normalization"] = norm_method
        sess.meta["report_mode"] = mode
        store.save_meta(sess)

        store.set_status(sess, "reporting", 85, "生成报告")
        files = reports.write_session_reports(
            sess.dir, sess.meta, data["segments"], norm_segments, norm_stats, analysis, agg
        )
        run_payload = {
            "session_id": sess.id,
            "source_paths": [str(p) for p in source_paths],
            "reports": [p.name for p in files],
            "llm": llm.describe(),
            "report_mode": mode,
        }
        if split_info:
            run_payload["split_audio"] = {
                "policy": split_info["policy"],
                "overlap_count": split_info["overlap_count"],
                "files": split_info["files"],
            }
        transcript.save_json(sess.path("run.json"), run_payload)
        store.set_status(sess, "done", 100, "完成")
        return sess
    except Exception as exc:  # noqa: BLE001
        store.set_status(sess, "failed", 100, "失败", error=f"{exc}\n{traceback.format_exc()[-2000:]}")
        raise
