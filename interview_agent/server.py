"""本地 Web 控制台（FastAPI）。

默认只监听 127.0.0.1，不暴露到公网。
页面提供：设备自检、开始/停止录音、录音试听/下载、手机文件上传、最近会话。
"""
from __future__ import annotations

import html
import json
import mimetypes
import queue
import socket
import tempfile
import threading
import time
import urllib.parse
import wave
import webbrowser
from datetime import datetime
from pathlib import Path

try:  # FastAPI 是 Web 可选依赖；CLI/录音不依赖它
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = object  # type: ignore[assignment,misc]

from . import config, db, docmgr, glossary, importer, manage_ui, profile, retranscribe, store
from .llm import LLM, LLMError
from .markdown_view import render_markdown
from .mix_audio import mix_tracks
from .pipeline import ingest
from .transcribe import transcribe_file
from .web_ui import INDEX_BODY, PAGE_CSS
from .ui_theme import SPA_JS

try:
    from starlette.concurrency import run_in_threadpool
except ImportError:  # pragma: no cover
    async def run_in_threadpool(func, *args, **kwargs):  # type: ignore[misc]
        return func(*args, **kwargs)

JOB_Q: queue.Queue = queue.Queue()
_LOCK = threading.Lock()
_ANALYZING: set[str] = set()
_ANALYZE_LOCK = threading.Lock()
_STATE: dict = {
    "job": None,          # None / probe / recording / stopping
    "out": None,          # 录音前缀
    "started": None,      # time.time()
    "error": None,
    "probe": None,
    "record": None,
}

AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".webm", ".ogg"}


def _worker() -> None:
    while True:
        job = JOB_Q.get()
        if job is None:
            return
        sid, path, company, role, round_, use_llm = job
        try:
            ingest(path=path, session_id=sid, company=company, role=role, round_=round_, use_llm=use_llm)
        except Exception:
            pass  # 状态已写入 status.json
        finally:
            JOB_Q.task_done()


def _start_worker() -> None:
    t = threading.Thread(target=_worker, daemon=True)
    t.start()


def _lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def _now_out(raw: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = raw / stamp
    n = 2
    while (raw / f"{out.name}.json").exists() or (raw / f"{out.name}.system.000.wav").exists():
        out = raw / f"{stamp}_{n}"
        n += 1
    return out


def _raw(data_dir: str | Path | None) -> Path:
    return config.raw_dir(data_dir)


def _wav_seconds(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / max(1, w.getframerate())
    except Exception:
        return 0.0


def _audio_url(name: str) -> str:
    return "/media/raw/" + urllib.parse.quote(name, safe="")


def _track_view(raw: Path, prefix: str, kind: str, label: str) -> dict | None:
    files = sorted(raw.glob(f"{prefix}.{kind}*.wav"))
    if not files:
        return None
    return {
        "kind": kind,
        "label": label,
        "seconds": round(sum(_wav_seconds(p) for p in files), 1),
        "files": [
            {"name": p.name, "url": _audio_url(p.name), "seconds": round(_wav_seconds(p), 1)}
            for p in files
        ],
    }


def _record_view(raw: Path, name: str, meta: dict | None = None) -> dict:
    meta = meta or {}
    sys_track = _track_view(raw, name, "system", "对方")
    mic_track = _track_view(raw, name, "mic", "我")
    tracks = [t for t in (sys_track, mic_track) if t]
    duration = float(meta.get("duration_sec") or 0)
    if not duration:
        duration = sum(
            _wav_seconds(p)
            for t in tracks
            for p in raw.glob(f"{name}.{t['kind']}*.wav")
        )
    started = meta.get("started_at")
    if not started:
        try:
            files = [p for p in raw.glob(f"{name}.*.wav") if p.is_file()]
            mtime = max(p.stat().st_mtime for p in files) if files else (raw / name).stat().st_mtime
            started = datetime.fromtimestamp(mtime).astimezone().isoformat(timespec="seconds")
        except Exception:
            started = ""
    sys_seconds = round(sys_track["seconds"], 1) if sys_track else 0.0
    mic_seconds = round(mic_track["seconds"], 1) if mic_track else 0.0
    warning = ""
    if mic_track and (not sys_track or sys_seconds < 0.5):
        dev = (meta.get("devices") or {}).get("system") or {}
        dev_name = dev.get("name", "")
        warning = (
            "没有捕获到对方声音"
            + (f"（回环：{dev_name}）" if dev_name else "")
            + "。请把会议输出切到默认扬声器/耳机，或到声音设置确认默认输出有对应回环。"
        )
    return {
        "name": name,
        "out": str(raw / name),
        "duration_sec": round(duration, 1),
        "started_at": started,
        "tracks": tracks,
        "system_files": len(sys_track["files"]) if sys_track else 0,
        "mic_files": len(mic_track["files"]) if mic_track else 0,
        "system_seconds": sys_seconds,
        "mic_seconds": mic_seconds,
        "warning": warning,
    }


def _recent(data_dir: str | Path | None, limit: int = 10, exclude: str | None = None) -> list[dict]:
    raw = _raw(data_dir)
    prefixes: dict[str, float] = {}
    for p in raw.glob("*.json"):
        prefixes[p.stem] = max(prefixes.get(p.stem, 0), p.stat().st_mtime)
    for pattern in ("*.system*.wav", "*.mic*.wav"):
        for p in raw.glob(pattern):
            prefix = p.name.split(".system", 1)[0].split(".mic", 1)[0]
            prefixes[prefix] = max(prefixes.get(prefix, 0), p.stat().st_mtime)
    rows: list[dict] = []
    for name in sorted(prefixes, key=lambda n: prefixes[n], reverse=True):
        if exclude and name == exclude:
            continue
        meta: dict = {}
        json_path = raw / f"{name}.json"
        if json_path.exists():
            try:
                meta = json.loads(json_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        view = _record_view(raw, name, meta)
        if not view["tracks"]:
            continue
        rows.append(view)
        if len(rows) >= limit:
            break
    return rows


def _docs_for_interview(data_dir: str | Path | None, interview_id: str) -> list[tuple[str, str]]:
    docs: list[tuple[str, str]] = []
    for session in store.list_sessions(data_dir):
        source = str(session.meta.get("source_name") or "")
        linked = str(session.meta.get("interview_id") or "")
        if interview_id not in source and interview_id != linked:
            continue
        for path in sorted(session.dir.glob("*.md")):
            docs.append((session.id, path.name))
    return docs


def _session_for_interview(data_dir: str | Path | None, interview_id: str) -> store.Session | None:
    found = None
    for session in store.list_sessions(data_dir):
        source = str(session.meta.get("source_name") or "")
        linked = str(session.meta.get("interview_id") or "")
        if interview_id not in source and interview_id != linked:
            continue
        if found is None or str(session.meta.get("created_at") or "") > str(found.meta.get("created_at") or ""):
            found = session
    return found


def _regenerate_worker(data_dir: str | Path | None, session_id: str) -> None:
    try:
        docmgr.regenerate_reports(data_dir, session_id)
    except Exception:
        pass  # 状态已写入 status.json
    finally:
        with _ANALYZE_LOCK:
            _ANALYZING.discard(session_id)


def _correct_worker(data_dir: str | Path | None, session_id: str) -> None:
    try:
        retranscribe.correct_session(data_dir, session_id, force=True)
    except Exception as exc:  # noqa: BLE001
        try:
            sess = store.load(data_dir, session_id)
            store.set_status(sess, "failed", 0, "AI 校正失败", str(exc))
        except Exception:  # noqa: BLE001
            pass
    finally:
        with _ANALYZE_LOCK:
            _ANALYZING.discard(session_id)


def _analyze_interview(data_dir: str | Path | None, interview_id: str) -> None:
    """转写一场已入库的面试，并在结束后把状态写回 SQLite。"""
    raw = _raw(data_dir)
    system = raw / f"{interview_id}.system.full.wav"
    mic = raw / f"{interview_id}.mic.full.wav"
    try:
        if not system.exists() or not mic.exists():
            raise FileNotFoundError("缺少整场 system/mic 文件")
        row = None
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            row = conn.execute("SELECT * FROM interviews WHERE id = ?", (interview_id,)).fetchone()
        if not row:
            raise FileNotFoundError("面试记录不存在")
        session = None
        for existing in store.list_sessions(data_dir):
            if existing.meta.get("interview_id") == interview_id or interview_id in str(existing.meta.get("source_name") or ""):
                if session is None or str(existing.meta.get("created_at") or "") > str(session.meta.get("created_at") or ""):
                    session = existing
        if session is None:
            session = store.create(
                data_dir,
                company=row["company"],
                role=row["role"],
                round_=row["round"],
                source_name=system.name,
            )
        session.meta.update(
            {
                "interview_id": interview_id,
                "company": row["company"],
                "role": row["role"],
                "round": row["round"],
                "source_name": system.name,
            }
        )
        store.save_meta(session)
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, interview_id, "transcribing")
        ingest(
            system_track=system,
            mic_track=mic,
            company=row["company"],
            role=row["role"],
            round_=row["round"],
            data_dir=data_dir,
            use_llm=True,
            session_id=session.id,
        )
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, interview_id, "done")
    except Exception:
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, interview_id, "failed")
    finally:
        with _ANALYZE_LOCK:
            _ANALYZING.discard(interview_id)


def _probe_view(payload: dict) -> dict:
    selected = payload.get("selected") or {}
    result = payload.get("result") or {}
    ev = payload.get("evaluation") or {}
    return {
        "system": {
            "name": (selected.get("system") or {}).get("name", ""),
            "profile": (selected.get("system") or {}).get("profile", ""),
            "rms_dbfs": (result.get("system") or {}).get("rms_dbfs"),
        },
        "mic": {
            "name": (selected.get("mic") or {}).get("name", ""),
            "profile": (selected.get("mic") or {}).get("profile", ""),
            "rms_dbfs": (result.get("mic") or {}).get("rms_dbfs"),
        },
        "passed": bool(ev.get("passed")),
        "reasons": ev.get("reasons") or [],
        "warnings": ev.get("warnings") or [],
        "advice": payload.get("advice") or [],
    }


def _probe_worker(seconds: float) -> None:
    try:
        from .probe import run_probe

        payload = run_probe(seconds=seconds)
        with _LOCK:
            _STATE["probe"] = _probe_view(payload)
    except Exception as exc:  # noqa: BLE001
        with _LOCK:
            _STATE["error"] = str(exc)
    finally:
        with _LOCK:
            _STATE["job"] = None


def _record_worker(out: Path) -> None:
    try:
        from .recorder import record

        meta = record(
            str(out),
            stop_file=str(out) + ".stop",
            preflight_seconds=0,
            segment_minutes=10.0,
            consent=True,
        )
        with _LOCK:
            _STATE["record"] = _record_view(out.parent, out.name, meta)
    except Exception as exc:  # noqa: BLE001
        with _LOCK:
            _STATE["error"] = str(exc)
    finally:
        with _LOCK:
            _STATE["job"] = None


def _begin(job: str, **extra) -> None:
    with _LOCK:
        if _STATE["job"]:
            raise RuntimeError("已有任务在进行中")
        _STATE.update({"job": job, "started": time.time(), "error": None})
        _STATE.update(extra)


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>{html.escape(title)}</title>
<style>{PAGE_CSS}</style>
</head><body>{body}<script id="spa-nav" data-spa="1">{SPA_JS}</script></body></html>"""


def create_app(data_dir: str | Path | None = None):
    from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
    from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

    app = FastAPI(title="面试录音复盘", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def _fresh_html(request, call_next):
        response = await call_next(request)
        if response.headers.get("content-type", "").startswith("text/html"):
            # The UI is server-rendered; never let the browser keep an old page
            # after a code change or a restart.
            response.headers["Cache-Control"] = "no-store"
        return response
    _start_worker()

    def ensure_ai_ready() -> None:
        if config.report_mode() != "ai":
            return
        try:
            LLM().require()
        except LLMError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/", response_class=HTMLResponse)
    def index():
        sessions = store.list_sessions(data_dir)
        rows = []
        for s in sessions[:50]:
            st = s.status.get("stage", "?")
            cls = "done" if st == "done" else ("failed" if st == "failed" else "")
            label = f"{s.meta.get('company', '')} / {s.meta.get('role', '')}".strip(" /")
            rows.append(
                f'<tr><td><a href="/session/{urllib.parse.quote(s.id)}">{html.escape(s.id)}</a><br>'
                f'<span class="muted">{html.escape(label or "未填写")}</span></td>'
                f'<td><span class="pill {cls}">{html.escape(st)}</span></td></tr>'
            )
        table = "".join(rows) or '<tr><td colspan="2" class="muted">还没有会话</td></tr>'
        return _page("面试录音", INDEX_BODY.replace("<!--SESSIONS-->", table))

    @app.get("/sessions", response_class=HTMLResponse)
    def sessions_page():
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            rows = db.list_interviews(conn)
        counts = {row["id"]: len(_docs_for_interview(data_dir, row["id"])) for row in rows}
        return HTMLResponse(manage_ui.sessions_page(rows, counts))

    @app.get("/interviews/{iid}", response_class=HTMLResponse)
    def interview_page(iid: str):
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            row = conn.execute("SELECT * FROM interviews WHERE id = ?", (iid,)).fetchone()
            if not row:
                raise HTTPException(404, "找不到这场面试")
            recordings = db.list_recordings(conn, iid)
        sess = _session_for_interview(data_dir, iid)
        stale = bool(sess.meta.get("reports_stale")) if sess else False
        return HTMLResponse(
            manage_ui.interview_page(row, recordings, _docs_for_interview(data_dir, iid), stale=stale)
        )

    @app.post("/interviews/{iid}/edit")
    def interview_edit(
        iid: str,
        company: str = Form(""),
        role: str = Form(""),
        round: str = Form(""),
        self_review: str = Form(""),
    ):
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            if not conn.execute("SELECT 1 FROM interviews WHERE id = ?", (iid,)).fetchone():
                raise HTTPException(404, "找不到这场面试")
            db.update_interview_meta(conn, iid, company, role, round)
            db.update_interview_review(conn, iid, self_review)
        return RedirectResponse(f"/interviews/{urllib.parse.quote(iid)}", status_code=303)

    @app.post("/interviews/{iid}/confirm")
    def interview_confirm(iid: str):
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            row = conn.execute("SELECT status FROM interviews WHERE id = ?", (iid,)).fetchone()
            if not row:
                raise HTTPException(404, "找不到这场面试")
            if row["status"] == "transcribed":
                db.update_interview_status(conn, iid, "confirmed")
        return RedirectResponse(f"/interviews/{urllib.parse.quote(iid)}", status_code=303)

    @app.post("/interviews/{iid}/analyze")
    def interview_analyze(iid: str):
        ensure_ai_ready()
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            row = conn.execute("SELECT status FROM interviews WHERE id = ?", (iid,)).fetchone()
            if not row:
                raise HTTPException(404, "找不到这场面试")
            if row["status"] == "transcribed":
                raise HTTPException(409, "请先确认转写稿，再生成 AI 复盘")
        with _ANALYZE_LOCK:
            if iid in _ANALYZING:
                raise HTTPException(409, "这场面试正在分析")
            _ANALYZING.add(iid)
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            db.update_interview_status(conn, iid, "transcribing")
        threading.Thread(target=_analyze_interview, args=(data_dir, iid), daemon=True).start()
        return RedirectResponse(f"/interviews/{urllib.parse.quote(iid)}", status_code=303)

    @app.post("/interviews/{iid}/regenerate")
    def interview_regenerate(iid: str):
        ensure_ai_ready()
        sess = _session_for_interview(data_dir, iid)
        if not sess:
            raise HTTPException(404, "这场面试还没有可用的转写文本")
        with _ANALYZE_LOCK:
            if sess.id in _ANALYZING:
                raise HTTPException(409, "这场面试正在重新生成报告")
            _ANALYZING.add(sess.id)
        store.set_status(sess, "analyzing", 5, "根据当前 01/02 重新生成 AI 报告（不重转写）")
        threading.Thread(target=_regenerate_worker, args=(data_dir, sess.id), daemon=True).start()
        return RedirectResponse(f"/session/{urllib.parse.quote(sess.id)}", status_code=303)

    @app.get("/recordings", response_class=HTMLResponse)
    def recordings_page():
        views = _recent(data_dir, limit=200)
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            linked = {row["id"] for row in db.list_interviews(conn)}
        return HTMLResponse(manage_ui.recordings_page(views, linked))

    def _memory_terms() -> list[dict]:
        return sorted(
            glossary.entries(data_dir),
            key=lambda item: (
                0 if item.get("status") == "trusted" else 1 if item.get("status") == "blocked" else 2,
                -int(item.get("count") or 0),
                str(item.get("wrong") or ""),
            ),
        )

    @app.get("/memory", response_class=HTMLResponse)
    def memory_page(request: Request):
        message = ""
        error = ""
        if request.query_params.get("saved"):
            message = "背景已保存。"
        elif request.query_params.get("term"):
            message = "术语已更新。"
        elif request.query_params.get("deleted"):
            message = "术语已删除。"
        if request.query_params.get("error"):
            error = str(request.query_params.get("error"))[:300]
        entries = _memory_terms()
        return HTMLResponse(
            manage_ui.memory_page(profile.load(data_dir), entries, message=message, error=error)
        )

    @app.post("/memory")
    async def memory_save(request: Request):
        form = await request.form()
        profile.save(data_dir, profile.parse_form(form))
        return RedirectResponse("/memory?saved=1", status_code=303)

    @app.post("/memory/extract")
    async def memory_extract(request: Request):
        form = await request.form()
        text = str(form.get("text") or "").strip()
        if not text:
            return RedirectResponse("/memory?error=" + urllib.parse.quote("请先输入一段话"), status_code=303)
        try:
            draft = await run_in_threadpool(profile.extract_from_text, text)
        except Exception as exc:  # noqa: BLE001
            return RedirectResponse(
                "/memory?error=" + urllib.parse.quote(f"AI 提取失败：{exc}"[:280]), status_code=303
            )
        return HTMLResponse(
            manage_ui.memory_page(
                draft,
                _memory_terms(),
                message="AI 已提取背景草稿，请逐项核对；确认后点“保存背景”。",
                source_text=text,
            )
        )

    @app.post("/memory/voice")
    async def memory_voice(request: Request):
        form = await request.form()
        upload = form.get("audio")
        if upload is None or not getattr(upload, "filename", ""):
            return RedirectResponse("/memory?error=" + urllib.parse.quote("请先选择一段语音"), status_code=303)
        suffix = Path(str(upload.filename)).suffix.lower() or ".m4a"
        if suffix not in {".wav", ".m4a", ".mp3", ".aac", ".webm", ".ogg", ".flac"}:
            return RedirectResponse("/memory?error=" + urllib.parse.quote("不支持的音频格式"), status_code=303)
        blob = await upload.read()
        if not blob:
            return RedirectResponse("/memory?error=" + urllib.parse.quote("音频文件为空"), status_code=303)
        if len(blob) > 40 * 1024 * 1024:
            return RedirectResponse("/memory?error=" + urllib.parse.quote("音频太大，请上传 40MB 以内的片段"), status_code=303)
        tmp_dir = config.data_dir(data_dir) / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=tmp_dir) as tmp:
                tmp.write(blob)
                tmp_path = Path(tmp.name)
            result = await run_in_threadpool(transcribe_file, tmp_path)
            text = " ".join(str(s.get("text") or "").strip() for s in result.get("segments", [])).strip()
            if not text:
                return RedirectResponse("/memory?error=" + urllib.parse.quote("没有识别到语音内容"), status_code=303)
            draft = await run_in_threadpool(profile.extract_from_text, text)
        except Exception as exc:  # noqa: BLE001
            return RedirectResponse(
                "/memory?error=" + urllib.parse.quote(f"语音提取失败：{exc}"[:280]), status_code=303
            )
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
        return HTMLResponse(
            manage_ui.memory_page(
                draft,
                _memory_terms(),
                message="语音已由本地 large-v3 转成文字，并提取背景草稿；请核对后保存。",
                source_text=text,
            )
        )

    @app.post("/memory/terms/add")
    async def memory_term_add(request: Request):
        form = await request.form()
        item = glossary.add_manual(data_dir, str(form.get("wrong") or ""), str(form.get("right") or ""))
        if item is None:
            return RedirectResponse(
                "/memory?error=" + urllib.parse.quote("误写至少 2 个字，且正确写法不能为空"),
                status_code=303,
            )
        return RedirectResponse("/memory?term=1", status_code=303)

    @app.post("/memory/terms/{action}")
    async def memory_term_action(action: str, request: Request):
        if action not in {"approve", "candidate", "block", "delete"}:
            raise HTTPException(404, "未知操作")
        form = await request.form()
        wrong = str(form.get("wrong") or "")
        if action == "delete":
            ok = glossary.delete_entry(data_dir, wrong)
            url = "/memory?deleted=1" if ok else "/memory?error=" + urllib.parse.quote("词条不存在")
        else:
            ok = glossary.set_status(
                data_dir,
                wrong,
                {"approve": "trusted", "candidate": "candidate", "block": "blocked"}[action],
            )
            url = "/memory?term=1" if ok else "/memory?error=" + urllib.parse.quote("词条不存在")
        return RedirectResponse(url, status_code=303)

    @app.post("/recordings/{name}/import")
    def recording_import(name: str):
        if not name or Path(name).name != name or any(ch in name for ch in ("/", "\\")):
            raise HTTPException(400, "非法录音名")
        with db.connect(db.db_path(data_dir)) as conn:
            db.init_db(conn)
            exists = conn.execute("SELECT 1 FROM interviews WHERE id = ?", (name,)).fetchone()
        if not exists:
            try:
                importer.import_recording(data_dir, name)
            except (FileNotFoundError, ValueError) as exc:
                raise HTTPException(400, str(exc)) from exc
        return RedirectResponse(f"/interviews/{urllib.parse.quote(name)}", status_code=303)

    def _linked_for_recording(name: str) -> list[dict]:
        linked: list[dict] = []
        for sess in store.list_sessions(data_dir):
            source = str(sess.meta.get("source_name") or "")
            if sess.meta.get("interview_id") == name or source.startswith(f"{name}."):
                linked.append(
                    {
                        "id": sess.id,
                        "company": sess.meta.get("company"),
                        "role": sess.meta.get("role"),
                        "status": sess.status.get("stage", ""),
                    }
                )
        return linked

    def _recording_delete_page(name: str, message: str = "", error: str = "") -> HTMLResponse:
        raw = config.raw_dir(data_dir)
        files = list(raw.glob(f"{name}.*")) if raw.exists() else []
        return HTMLResponse(
            manage_ui.delete_recording_page(
                name, _linked_for_recording(name), len(files), message=message, error=error
            )
        )

    @app.get("/recordings/{name}/delete", response_class=HTMLResponse)
    def recording_delete_page(name: str, error: str = ""):
        if not name or Path(name).name != name or "/" in name or "\\" in name:
            raise HTTPException(400, "非法录音编号")
        raw = config.raw_dir(data_dir)
        if not any(raw.glob(f"{name}.*")):
            raise HTTPException(404, "录音不存在")
        return _recording_delete_page(name, error=error)

    @app.post("/recordings/{name}/delete")
    async def recording_delete(name: str, request: Request):
        form = await request.form()
        confirm_name = str(form.get("confirm_name", ""))
        try:
            docmgr.delete_recording(data_dir, name, confirm_name)
        except ValueError as exc:
            return _recording_delete_page(name, error=str(exc))
        except FileNotFoundError:
            raise HTTPException(404, "录音不存在")
        return RedirectResponse("/recordings", status_code=303)

    @app.get("/docs", response_class=HTMLResponse)
    def docs_page():
        groups: list[dict] = []
        for session in store.list_sessions(data_dir):
            docs = [
                (path.name, f"/session/{urllib.parse.quote(session.id)}/doc/{urllib.parse.quote(path.name)}")
                for path in sorted(session.dir.glob("*.md"))
            ]
            if not docs:
                continue
            meta = session.meta
            subtitle_parts = [meta.get("role") or "未填写岗位", meta.get("round") or "未填写轮次"]
            if meta.get("company"):
                title = meta["company"]
            else:
                title = "未填写公司"
            groups.append(
                {
                    "sid": session.id,
                    "title": title,
                    "subtitle": " · ".join(subtitle_parts) + f" · {session.id}",
                    "date": (meta.get("created_at") or "")[:16].replace("T", " "),
                    "docs": docs,
                }
            )
        return HTMLResponse(manage_ui.docs_page(groups))

    @app.get("/api/status")
    def api_status():
        with _LOCK:
            state = dict(_STATE)
        elapsed = time.time() - state["started"] if state.get("started") else 0
        exclude = ""
        if state.get("job") in {"recording", "stopping"} and state.get("out"):
            exclude = Path(str(state["out"])).name
        return {
            "job": state.get("job"),
            "out": state.get("out"),
            "started": state.get("started"),
            "elapsed": round(elapsed, 1),
            "error": state.get("error") or "",
            "probe": state.get("probe"),
            "record": state.get("record"),
            "recent": _recent(data_dir, exclude=exclude or None),
        }

    @app.get("/media/raw/{name:path}")
    def raw_media(name: str):
        raw = _raw(data_dir).resolve()
        target = (raw / name).resolve()
        if target.parent != raw or not target.is_file() or target.suffix.lower() not in AUDIO_SUFFIXES:
            raise HTTPException(404, "找不到录音")
        return FileResponse(target)

    @app.post("/api/probe")
    def api_probe(seconds: float = Form(10.0)):
        seconds = min(30.0, max(3.0, float(seconds)))
        try:
            _begin("probe", out=None)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))
        threading.Thread(target=_probe_worker, args=(seconds,), daemon=True).start()
        return {"ok": True, "seconds": seconds}

    @app.post("/api/record/start")
    def api_record_start(consent: str = Form("")):
        if consent not in {"1", "true", "yes", "on"}:
            raise HTTPException(400, "需要先确认已告知并同意录音")
        raw = _raw(data_dir)
        out = _now_out(raw)
        try:
            _begin("recording", out=str(out), record=None, error=None)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))
        threading.Thread(target=_record_worker, args=(out,), daemon=True).start()
        return {"ok": True, "out": str(out)}

    @app.post("/api/record/stop")
    def api_record_stop():
        with _LOCK:
            job = _STATE.get("job")
            out = _STATE.get("out")
            if job != "recording" or not out:
                raise HTTPException(409, "当前没有正在录音")
            _STATE["job"] = "stopping"
        Path(str(out) + ".stop").write_text("stop", encoding="utf-8")
        return {"ok": True, "out": out}

    @app.post("/api/verify")
    def api_verify(prefix: str = Form(...)):
        from .recorder import verify

        raw = _raw(data_dir).resolve()
        if "/" in prefix or "\\" in prefix or Path(prefix).name != prefix:
            raise HTTPException(400, "非法路径")
        name = prefix
        target = (raw / name).resolve()
        if raw not in target.parents:
            raise HTTPException(400, "非法路径")
        if not (target.with_suffix(".json").exists() or list(raw.glob(f"{name}.system*.wav"))):
            raise HTTPException(404, "找不到这段录音")
        result = verify(str(target))
        return {
            "prefix": result.get("prefix"),
            "passed": result.get("passed"),
            "reasons": result.get("reasons") or [],
            "system": result.get("system"),
            "mic": result.get("mic"),
        }

    @app.post("/api/record/analyze")
    def api_record_analyze(prefix: str = Form(...)):
        ensure_ai_ready()
        with _LOCK:
            if _STATE.get("job") in {"recording", "stopping"}:
                raise HTTPException(409, "正在录音或停止中，结束这场录音后再生成复盘")
        raw = _raw(data_dir).resolve()
        if "/" in prefix or "\\" in prefix or Path(prefix).name != prefix:
            raise HTTPException(400, "非法路径")
        target = (raw / prefix).resolve()
        if raw not in target.parents:
            raise HTTPException(400, "非法路径")
        system_files = sorted(raw.glob(f"{prefix}.system*.wav"))
        mic_files = sorted(raw.glob(f"{prefix}.mic*.wav"))
        if not system_files or not mic_files:
            raise HTTPException(400, "这段录音缺少对方或我的音轨，无法生成复盘")

        sess = store.create(data_dir, source_name=f"{prefix}.wav")
        src_dir = sess.dir / "source"
        src_dir.mkdir(exist_ok=True)
        dst = src_dir / "recording.wav"
        try:
            mix_tracks(system_files, mic_files, dst)
        except Exception as exc:
            raise HTTPException(400, f"音频合并失败：{exc}")
        JOB_Q.put((sess.id, str(dst), "", "", "", True))
        return {
            "ok": True,
            "sid": sess.id,
            "url": f"/session/{urllib.parse.quote(sess.id)}",
        }

    @app.post("/upload")
    async def upload(
        file: UploadFile = File(...),
        company: str = Form(""),
        role: str = Form(""),
        round: str = Form(""),
    ):
        ensure_ai_ready()
        sess = store.create(data_dir, company=company, role=role, round_=round, source_name=file.filename or "upload")
        src_dir = sess.dir / "source"
        src_dir.mkdir(exist_ok=True)
        safe_name = Path(file.filename or "upload.bin").name
        dst = src_dir / safe_name
        with dst.open("wb") as f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
        JOB_Q.put((sess.id, str(dst), company, role, round, True))
        return RedirectResponse(url=f"/session/{urllib.parse.quote(sess.id)}", status_code=303)

    @app.get("/session/{sid}/media/{name:path}")
    def session_media(sid: str, name: str):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        target = (s.dir / name).resolve()
        if s.dir.resolve() not in target.parents or not target.is_file() or target.suffix.lower() not in AUDIO_SUFFIXES:
            raise HTTPException(404, "文件不存在")
        return FileResponse(target, media_type=mimetypes.guess_type(target.name)[0] or "application/octet-stream")

    @app.get("/session/{sid}", response_class=HTMLResponse)
    def session_page(request: Request, sid: str):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        st = s.status
        stage = st.get("stage", "?")
        meta = {**s.meta, "id": s.id, "status": stage}
        if stage == "failed":
            return HTMLResponse(
                manage_ui.status_page(meta, stage, int(st.get("progress", 0)), st.get("message", ""), st.get("error", ""))
            )
        if stage not in {"done", "transcribed", "confirmed", "recorded"}:
            return HTMLResponse(
                manage_ui.status_page(meta, stage, int(st.get("progress", 0)), st.get("message", ""))
            )
        docs = [
            (p.name, f"/session/{urllib.parse.quote(s.id)}/doc/{urllib.parse.quote(p.name)}")
            for p in sorted(s.dir.glob("*.md"))
        ]
        audio = []
        for folder in (s.dir / "source", s.dir / "audio"):
            if not folder.exists():
                continue
            for p in sorted(folder.glob("*")):
                if not p.is_file() or p.suffix.lower() not in AUDIO_SUFFIXES:
                    continue
                rel = p.relative_to(s.dir).as_posix()
                audio.append(
                    {
                        "tag": p.suffix.lstrip(".").upper() or "AUDIO",
                        "name": p.name,
                        "url": f"/session/{urllib.parse.quote(s.id)}/media/{urllib.parse.quote(rel, safe='/')}",
                        "seconds": f"{_wav_seconds(p):.1f}s" if p.suffix.lower() == ".wav" else "",
                    }
                )
        msg = ""
        if request.query_params.get("confirmed"):
            msg = "01/02 文本已确认。"
        elif request.query_params.get("deleted"):
            msg = "报告已移到 archive/trash。"
        elif s.meta.get("regenerated_at"):
            msg = "报告已从当前 01/02 重新生成（没有重新转写）。"
        return HTMLResponse(
            manage_ui.session_page(meta, docs, audio, message=msg, changes_count=int(s.meta.get("correction_change_count") or 0))
        )

    @app.get("/session/{sid}/doc/{name}", response_class=HTMLResponse)
    def session_doc(request: Request, sid: str, name: str):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        if Path(name).name != name or not name.lower().endswith(".md"):
            raise HTTPException(404, "文件不存在")
        target = (s.dir / name).resolve()
        if s.dir.resolve() not in target.parents or not target.is_file():
            raise HTTPException(404, "文件不存在")
        docs = [
            (p.name, f"/session/{urllib.parse.quote(s.id)}/doc/{urllib.parse.quote(p.name)}")
            for p in sorted(s.dir.glob("*.md"))
        ]
        content = render_markdown(target.read_text(encoding="utf-8"))
        meta = {**s.meta, "id": s.id}
        msg = "已保存文本并重建 01/02；如果 03–06 之前存在，它们已标记为过期。" if request.query_params.get("saved") else ""
        return HTMLResponse(manage_ui.doc_page(meta, docs, name, content, message=msg))

    @app.get("/session/{sid}/edit/{name}", response_class=HTMLResponse)
    def session_edit_page(sid: str, name: str):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        try:
            segments = docmgr.editable_segments(data_dir, sid, name)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        docs = [
            (p.name, f"/session/{urllib.parse.quote(s.id)}/doc/{urllib.parse.quote(p.name)}")
            for p in sorted(s.dir.glob("*.md"))
        ]
        meta = {**s.meta, "id": s.id}
        return HTMLResponse(manage_ui.edit_page(meta, docs, name, segments))

    @app.post("/session/{sid}/edit/{name}")
    async def session_edit_save(request: Request, sid: str, name: str):
        try:
            s = store.load(data_dir, sid)
            current = docmgr.editable_segments(data_dir, sid, name)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        form = await request.form()
        edits = []
        for i in range(len(current)):
            edits.append(
                {
                    "text": str(form.get(f"text_{i}", "")).strip(),
                    "speaker": str(form.get(f"speaker_{i}", current[i].get("speaker") or "unknown")),
                }
            )
        try:
            docmgr.save_segments(data_dir, sid, name, edits)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return RedirectResponse(
            f"/session/{urllib.parse.quote(sid)}/doc/{urllib.parse.quote(name)}?saved=1",
            status_code=303,
        )

    @app.post("/session/{sid}/doc/{name}/delete")
    def session_doc_delete(sid: str, name: str):
        try:
            dest = docmgr.delete_doc(data_dir, sid, name)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except FileNotFoundError:
            raise HTTPException(404, "报告不存在")
        return RedirectResponse(
            f"/session/{urllib.parse.quote(sid)}?deleted=1&dest={urllib.parse.quote(dest)}",
            status_code=303,
        )

    @app.post("/session/{sid}/regenerate")
    def session_regenerate(sid: str):
        ensure_ai_ready()
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        with _ANALYZE_LOCK:
            if sid in _ANALYZING:
                raise HTTPException(409, "这场面试正在重新生成报告")
            _ANALYZING.add(sid)
        store.set_status(s, "analyzing", 5, "根据当前 01/02 重新生成 AI 报告（不重转写）")
        threading.Thread(target=_regenerate_worker, args=(data_dir, sid), daemon=True).start()
        return RedirectResponse(f"/session/{urllib.parse.quote(sid)}", status_code=303)

    @app.post("/session/{sid}/confirm")
    async def session_confirm(request: Request, sid: str):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        form = await request.form()
        s.meta["confirmed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        s.meta["pending_review"] = False
        store.save_meta(s)
        store.set_status(s, "confirmed", 25, "01/02 文本已人工确认，可以生成 AI 报告")
        if str(form.get("next") or "") == "changes":
            return RedirectResponse(f"/session/{urllib.parse.quote(sid)}/changes", status_code=303)
        return RedirectResponse(f"/session/{urllib.parse.quote(sid)}?confirmed=1", status_code=303)

    @app.get("/session/{sid}/changes", response_class=HTMLResponse)
    def session_changes(sid: str):
        try:
            s = store.load(data_dir, sid)
            payload = docmgr.correction_changes(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "还没有修改记录，请先做一次 AI 校正")
        meta = {**s.meta, "id": s.id}
        return HTMLResponse(manage_ui.changes_page(meta, payload))

    @app.post("/session/{sid}/correct")
    def session_correct(sid: str):
        ensure_ai_ready()
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        with _ANALYZE_LOCK:
            if sid in _ANALYZING:
                raise HTTPException(409, "这场面试正在处理，请稍候")
            _ANALYZING.add(sid)
        store.set_status(s, "correcting", 10, "AI 术语校正中：只改 01/02，不生成 03–06")
        threading.Thread(target=_correct_worker, args=(data_dir, sid), daemon=True).start()
        return RedirectResponse(f"/session/{urllib.parse.quote(sid)}", status_code=303)

    @app.get("/session/{sid}/files/{name}")
    def session_file(sid: str, name: str, download: str | None = None):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        target = (s.dir / name).resolve()
        if s.dir.resolve() not in target.parents or target.suffix.lower() not in {".md", ".json", ".txt", ".html"}:
            raise HTTPException(404, "文件不存在")
        if not target.exists():
            raise HTTPException(404, "文件不存在")
        if target.suffix.lower() == ".md" and download != "1":
            # Old bookmarks and copied links point at raw .md files. Show the
            # rendered page instead; the explicit download link adds ?download=1.
            return RedirectResponse(
                f"/session/{urllib.parse.quote(sid)}/doc/{urllib.parse.quote(name)}",
                status_code=307,
            )
        media_type = {
            ".md": "text/markdown; charset=utf-8",
            ".html": "text/html; charset=utf-8",
        }.get(target.suffix.lower(), "application/json")
        headers = (
            {"Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(target.name)}
            if download == "1"
            else None
        )
        return FileResponse(target, media_type=media_type, headers=headers)

    @app.get("/cross", response_class=HTMLResponse)
    def cross_page():
        p = config.cross_dir(data_dir) / "跨场共性分析.md"
        if not p.exists():
            body = """<div class="shell"><div class="card" style="margin-top:24px">
              <h1 style="font-size:30px">跨场分析</h1>
              <p class="muted">还没有生成。先完成至少一场，然后运行 <code>python cli.py cross</code>。</p>
              <p><a href="/">← 返回录音首页</a></p></div></div>"""
            return _page("跨场分析", body)
        text = p.read_text(encoding="utf-8")
        body = f"""<div class="page-head"><div><h1>跨场共性分析</h1><div class="muted">多场面试的共性、趋势和训练计划</div></div><a class="btn" href="/docs">返回报告</a></div>
<div class="card pad"><div class="doc-actions"><a class="btn small ghost" href="/cross/file">下载原始 Markdown</a></div><article class="md">{render_markdown(text)}</article></div>"""
        return manage_ui._shell("跨场分析", body, "cross")

    @app.get("/cross/file")
    def cross_file():
        p = config.cross_dir(data_dir) / "跨场共性分析.md"
        if not p.exists():
            raise HTTPException(404, "还没有跨场分析")
        return FileResponse(p, media_type="text/markdown; charset=utf-8")

    @app.get("/health")
    def health():
        return {"ok": True}

    return app


def _quiet_loop_errors(loop, context):
    exc = context.get("exception")
    if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
        return
    loop.default_exception_handler(context)


def main(host: str = "127.0.0.1", port: int = 8765, data_dir: str | Path | None = None, open_browser: bool = False) -> None:
    try:
        import asyncio
        import uvicorn
    except Exception as exc:  # noqa: BLE001
        raise ModuleNotFoundError("缺少 uvicorn。安装：pip install fastapi uvicorn python-multipart") from exc

    app = create_app(data_dir)
    ip = _lan_ip()
    print(f"[serve] 本机访问: http://127.0.0.1:{port}")
    if host in {"0.0.0.0", "::"}:
        print(f"[serve] 局域网访问: http://{ip}:{port}（手机上传用）")
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    uv_config = uvicorn.Config(app, host=host, port=port, log_level="info")
    uv_server = uvicorn.Server(uv_config)

    async def run() -> None:
        asyncio.get_running_loop().set_exception_handler(_quiet_loop_errors)
        await uv_server.serve()

    asyncio.run(run())
