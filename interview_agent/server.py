"""本地 Web 控制台（FastAPI）。

默认只监听 127.0.0.1，不暴露到公网。
页面提供：设备自检、开始/停止录音、校验、手机文件上传、最近会话。
"""
from __future__ import annotations

import html
import json
import queue
import socket
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path

from . import config, store
from .pipeline import ingest

JOB_Q: queue.Queue = queue.Queue()
_LOCK = threading.Lock()
_STATE: dict = {
    "job": None,          # None / probe / recording / stopping
    "out": None,          # 录音前缀
    "started": None,      # time.time()
    "error": None,
    "probe": None,
    "record": None,
}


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


def _recent(data_dir: str | Path | None, limit: int = 8) -> list[dict]:
    raw = _raw(data_dir)
    rows: list[dict] = []
    for p in sorted(raw.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            meta = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if "duration_sec" not in meta or "segments" not in meta:
            continue
        segs = meta.get("segments") or {}
        rows.append(
            {
                "name": p.stem,
                "duration_sec": round(float(meta.get("duration_sec") or 0), 1),
                "started_at": meta.get("started_at", ""),
                "system_files": len(segs.get("system") or []),
                "mic_files": len(segs.get("mic") or []),
            }
        )
        if len(rows) >= limit:
            break
    return rows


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
            _STATE["record"] = {
                "duration_sec": round(float(meta.get("duration_sec") or 0), 1),
                "out": str(out),
                "segments": meta.get("segments") or {},
            }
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
<title>{html.escape(title)}</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
         margin: 0; padding: 18px; background: #f5f6f8; color: #1f2328; }}
  .card {{ background: #fff; border-radius: 14px; padding: 16px; margin-bottom: 14px;
           box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  h1 {{ font-size: 20px; margin: 0 0 12px; }}
  h2 {{ font-size: 16px; margin: 0 0 10px; }}
  label {{ display: block; font-size: 13px; color: #57606a; margin: 10px 0 4px; }}
  input[type=text], input[type=file] {{ width: 100%; box-sizing: border-box; padding: 10px;
         border: 1px solid #d0d7de; border-radius: 10px; font-size: 16px; background: #fff; }}
  button {{ width: 100%; margin-top: 14px; padding: 13px; border: 0; border-radius: 12px;
            background: #1f6feb; color: #fff; font-size: 16px; font-weight: 600; }}
  button:disabled {{ background: #8bb3f0; }}
  a {{ color: #1f6feb; text-decoration: none; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 4px; border-bottom: 1px solid #eaeef2; }}
  .muted {{ color: #6e7781; font-size: 12px; }}
  .pill {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; background: #eaeef2; }}
  .done {{ background: #dafbe1; color: #116329; }}
  .failed {{ background: #ffebe9; color: #a40e26; }}
  pre {{ white-space: pre-wrap; word-break: break-word; font-size: 12px; }}
  .file {{ padding: 10px 0; border-bottom: 1px solid #eaeef2; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
  .grid button {{ margin-top: 0; }}
  button.stop {{ background: #cf222e; }}
  button.ghost {{ background: #eaeef2; color: #1f2328; }}
  .status {{ font-size: 14px; line-height: 1.8; }}
  .ok {{ color: #116329; font-weight: 600; }}
  .bad {{ color: #a40e26; font-weight: 600; }}
  .bar {{ display: flex; align-items: center; gap: 10px; }}
  .bar input {{ width: auto; }}
</style></head><body>{body}</body></html>"""


INDEX_BODY = r"""
<div class="card">
  <h1>面试录音控制台</h1>
  <p class="muted">本机运行；同一 Wi-Fi 下手机可访问；不要暴露到公网。先自检，再录音；录完点停止并校验。</p>
  <div class="status">
    状态：<b id="job">读取中…</b><br>
    输出：<code id="out">—</code><br>
    时长：<span id="elapsed">—</span>
  </div>
  <p id="msg" class="bad"></p>
  <div class="grid">
    <button class="ghost" id="btn-probe">1. 设备自检（10 秒）</button>
    <button id="btn-start">2. 开始录音</button>
    <button class="stop" id="btn-stop">停止录音</button>
    <button class="ghost" id="btn-refresh">刷新状态</button>
  </div>
  <label class="bar"><input type="checkbox" id="consent"> 我已告知面试官并同意录音（合规要求）</label>
  <p class="muted">自检时请让如流/会议出声并说话；录音会直接使用 Windows 默认输出回环和默认麦克风。</p>
</div>

<div class="card">
  <h2>自检结果</h2>
  <div id="probe" class="muted">还没有自检。</div>
</div>

<div class="card">
  <h2>最近录音</h2>
  <div id="record" class="muted">还没有录音。</div>
  <table><thead><tr><th>开始时间</th><th>时长</th><th>轨道</th><th></th></tr></thead>
    <tbody id="recent"><tr><td colspan="4" class="muted">加载中…</td></tr></tbody></table>
</div>

<div class="card">
  <h2>手机文件上传（可选）</h2>
  <p class="muted">手机和电脑同一 Wi-Fi 时，手机浏览器打开本机的局域网地址；上传后自动转写分析。</p>
  <form action="/upload" method="post" enctype="multipart/form-data">
    <label>录音 / 视频 / 转录 JSON</label>
    <input type="file" name="file" accept="audio/*,video/*,.json,.txt,.md" required>
    <label>公司</label><input type="text" name="company" placeholder="可选">
    <label>岗位</label><input type="text" name="role" placeholder="可选">
    <label>轮次</label><input type="text" name="round" placeholder="可选，如 二面">
    <button type="submit">上传并分析</button>
  </form>
</div>

<div class="card">
  <h2>最近会话</h2>
  <table><!--SESSIONS--></table>
  <p class="muted"><a href="/cross">跨场共性分析</a></p>
</div>

<script>
(function () {
  const $ = (id) => document.getElementById(id);
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }
  function fmt(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return (h ? h + "h " : "") + (m ? m + "m " : "") + s + "s";
  }
  async function post(url, data) {
    const res = await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/x-www-form-urlencoded"},
      body: new URLSearchParams(data || {})
    });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(j.detail || res.statusText);
    return j;
  }
  async function act(fn) {
    $("msg").textContent = "";
    try { await fn(); } catch (e) { $("msg").textContent = e.message || String(e); }
    await refresh();
  }
  function renderProbe(p) {
    if (!p) { $("probe").textContent = "还没有自检。"; return; }
    const sys = p.system || {}, mic = p.mic || {};
    const lines = [];
    lines.push(`<b class="${p.passed ? "ok" : "bad"}">${p.passed ? "通过" : "未通过"}</b>`);
    lines.push(`对方：${esc(sys.name)} · ${esc(sys.profile)} · RMS ${sys.rms_dbfs == null ? "—" : Number(sys.rms_dbfs).toFixed(1)} dBFS`);
    lines.push(`麦克风：${esc(mic.name)} · ${esc(mic.profile)} · RMS ${mic.rms_dbfs == null ? "—" : Number(mic.rms_dbfs).toFixed(1)} dBFS`);
    if ((p.reasons || []).length) lines.push(`<span class="bad">失败：${esc(p.reasons.join("；"))}</span>`);
    if ((p.warnings || []).length) lines.push(`警告：${esc(p.warnings.join("；"))}`);
    if ((p.advice || []).length) lines.push(`建议：${esc(p.advice.join("；"))}`);
    $("probe").innerHTML = lines.join("<br>");
  }
  function renderRecord(r) {
    if (!r) { $("record").textContent = "还没有录音。"; return; }
    const segs = r.segments || {};
    $("record").innerHTML = `<b>已保存 ${r.duration_sec || 0}s</b> · ${esc(r.out || "")}<br>` +
      `<span class="muted">system ${ (segs.system || []).length } 个文件，mic ${ (segs.mic || []).length } 个文件</span>`;
  }
  function renderRecent(rows) {
    const tb = $("recent");
    if (!rows || !rows.length) { tb.innerHTML = '<tr><td colspan="4" class="muted">还没有录音</td></tr>'; return; }
    tb.innerHTML = "";
    rows.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${esc(r.started_at || r.name)}</td><td>${r.duration_sec}s</td>` +
        `<td>${r.system_files} / ${r.mic_files}</td><td></td>`;
      const td = tr.querySelector("td:last-child");
      const b = document.createElement("button");
      b.className = "ghost";
      b.style.marginTop = "0";
      b.textContent = "校验";
      b.onclick = () => act(async () => {
        const v = await post("/api/verify", {prefix: r.name});
        alert((v.passed ? "校验通过\n" : "校验失败\n") + (v.reasons || []).join("\n"));
      });
      td.appendChild(b);
      tb.appendChild(tr);
    });
  }
  async function refresh() {
    let s;
    try {
      s = await (await fetch("/api/status")).json();
    } catch (e) {
      $("job").textContent = "无法连接本地服务";
      return;
    }
    const labels = {probe: "设备自检中…", recording: "录音中", stopping: "正在停止…"};
    $("job").textContent = labels[s.job] || "空闲";
    $("out").textContent = s.out || "—";
    $("elapsed").textContent = s.started ? fmt((Date.now() / 1000) - s.started) : "—";
    $("msg").textContent = s.error || "";
    $("btn-start").disabled = !!s.job;
    $("btn-stop").disabled = s.job !== "recording";
    $("btn-probe").disabled = !!s.job;
    renderProbe(s.probe);
    renderRecord(s.record);
    renderRecent(s.recent);
  }
  $("btn-probe").onclick = () => act(() => post("/api/probe", {seconds: "10"}));
  $("btn-start").onclick = () => {
    if (!$("consent").checked) { $("msg").textContent = "请先勾选已告知并同意录音。"; return; }
    if (!confirm("确认已告知面试官并同意录音？")) return;
    act(() => post("/api/record/start", {consent: "1"}));
  };
  $("btn-stop").onclick = () => act(() => post("/api/record/stop"));
  $("btn-refresh").onclick = refresh;
  setInterval(refresh, 2000);
  refresh();
})();
</script>
"""


def create_app(data_dir: str | Path | None = None):
    from fastapi import FastAPI, File, Form, HTTPException, UploadFile
    from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

    app = FastAPI(title="面试录音复盘")
    _start_worker()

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
        return _page("面试录音控制台", INDEX_BODY.replace("<!--SESSIONS-->", table))

    @app.get("/api/status")
    def api_status():
        with _LOCK:
            state = dict(_STATE)
        elapsed = time.time() - state["started"] if state.get("started") else 0
        return {
            "job": state.get("job"),
            "out": state.get("out"),
            "started": state.get("started"),
            "elapsed": round(elapsed, 1),
            "error": state.get("error") or "",
            "probe": state.get("probe"),
            "record": state.get("record"),
            "recent": _recent(data_dir),
        }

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

    @app.post("/upload")
    async def upload(
        file: UploadFile = File(...),
        company: str = Form(""),
        role: str = Form(""),
        round: str = Form(""),
    ):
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

    @app.get("/session/{sid}", response_class=HTMLResponse)
    def session_page(sid: str):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        st = s.status
        stage = st.get("stage", "?")
        if stage not in ("done", "failed"):
            body = f"""
            <div class="card"><h1>分析中…</h1>
              <p>会话：<code>{html.escape(s.id)}</code></p>
              <p>阶段：<b>{html.escape(stage)}</b>（{st.get('progress', 0)}%）</p>
              <p class="muted">{html.escape(st.get('message', ''))}</p>
              <p class="muted">页面每 4 秒自动刷新。</p>
            </div>"""
            page = _page("分析中", body)
            page = page.replace("</head>", '<meta http-equiv="refresh" content="4"></head>')
            return page
        if stage == "failed":
            body = f"""<div class="card"><h1>分析失败</h1>
              <p>会话：<code>{html.escape(s.id)}</code></p>
              <pre>{html.escape(st.get('error', ''))[-4000:]}</pre>
              <p><a href="/">返回</a></p></div>"""
            return _page("失败", body)

        links = []
        for p in sorted(s.dir.glob("*.md")):
            url = f"/session/{urllib.parse.quote(s.id)}/files/{urllib.parse.quote(p.name)}"
            links.append(f'<div class="file"><a href="{url}">{html.escape(p.name)}</a></div>')
        body = f"""
        <div class="card">
          <h1>分析完成</h1>
          <p class="muted">{html.escape(s.meta.get('company', ''))} / {html.escape(s.meta.get('role', ''))}
             · {html.escape(s.meta.get('created_at', '')[:19])}</p>
          <p class="muted">LLM：{'已启用' if s.meta.get('llm_used') else '规则版'}</p>
          {''.join(links)}
        </div>
        <div class="card"><a href="/">← 返回</a></div>"""
        return _page("分析完成", body)

    @app.get("/session/{sid}/files/{name}")
    def session_file(sid: str, name: str):
        try:
            s = store.load(data_dir, sid)
        except FileNotFoundError:
            raise HTTPException(404, "会话不存在")
        target = (s.dir / name).resolve()
        if s.dir.resolve() not in target.parents or target.suffix.lower() not in {".md", ".json", ".txt"}:
            raise HTTPException(404, "文件不存在")
        if not target.exists():
            raise HTTPException(404, "文件不存在")
        return FileResponse(target, media_type="text/markdown; charset=utf-8" if target.suffix == ".md" else "application/json")

    @app.get("/cross", response_class=HTMLResponse)
    def cross_page():
        p = config.cross_dir(data_dir) / "跨场共性分析.md"
        if not p.exists():
            body = """<div class="card"><h1>跨场分析</h1>
              <p class="muted">还没有生成。先完成至少一场，然后运行 <code>python cli.py cross</code>。</p>
              <p><a href="/">返回</a></p></div>"""
            return _page("跨场分析", body)
        text = p.read_text(encoding="utf-8")
        body = f"""<div class="card"><h1>跨场共性分析</h1>
          <pre>{html.escape(text)}</pre>
          <p><a href="/cross/file">查看原始 Markdown</a> · <a href="/">返回</a></p></div>"""
        return _page("跨场分析", body)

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


def main(host: str = "127.0.0.1", port: int = 8765, data_dir: str | Path | None = None, open_browser: bool = False) -> None:
    try:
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
    uvicorn.run(app, host=host, port=port, log_level="info")
