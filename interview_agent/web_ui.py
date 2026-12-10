"""本地 Web 控制台的 HTML/CSS。

刻意保持零构建、零外部资源：页面直接由 FastAPI 返回，断网也能用。
"""
from __future__ import annotations

PAGE_CSS = r"""
:root {
  color-scheme: light;
  --bg: #f3f1eb;
  --surface: #fbfaf6;
  --surface-2: #ffffff;
  --ink: #1c211e;
  --muted: #68716b;
  --line: #e1ded5;
  --accent: #1f6b58;
  --accent-strong: #175244;
  --accent-soft: #e4efe9;
  --danger: #a83a31;
  --danger-soft: #f7e7e4;
  --ok: #2d6a4f;
  --shadow: 0 1px 2px rgba(28, 33, 30, .04), 0 18px 40px rgba(28, 33, 30, .06);
  --radius: 18px;
  --mono: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --bg: #151916;
    --surface: #1c211d;
    --surface-2: #232923;
    --ink: #eef1ec;
    --muted: #a1aaa3;
    --line: #333a33;
    --accent: #6fc3a5;
    --accent-strong: #9adbc2;
    --accent-soft: #223a31;
    --danger: #f19a90;
    --danger-soft: #3d2623;
    --ok: #8fd3b2;
    --shadow: 0 1px 2px rgba(0, 0, 0, .24), 0 18px 40px rgba(0, 0, 0, .18);
  }
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif;
  font-size: 15px;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
button, input { font: inherit; }
button { cursor: pointer; }
button:focus-visible, a:focus-visible, input:focus-visible, summary:focus-visible, audio:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 55%, transparent);
  outline-offset: 3px;
}
.hidden { display: none !important; }
.shell { width: min(1160px, calc(100% - 36px)); margin: 0 auto; padding: 22px 0 54px; }
.topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 4px 2px 26px;
}
.brand { display: flex; align-items: center; gap: 11px; color: var(--ink); }
.brand:hover { text-decoration: none; }
.brand-mark {
  width: 38px; height: 38px; border-radius: 12px; background: var(--accent);
  display: grid; place-items: center; color: #fff; box-shadow: 0 5px 14px rgba(31, 107, 88, .22);
}
.brand-mark svg { width: 21px; height: 21px; }
.brand strong { display: block; font-size: 15px; letter-spacing: .01em; }
.brand small { display: block; color: var(--muted); font-size: 11px; letter-spacing: .06em; }
.topbar-note {
  display: inline-flex; align-items: center; gap: 7px; color: var(--muted);
  font-size: 12px; border: 1px solid var(--line); background: var(--surface);
  padding: 7px 11px; border-radius: 999px;
}
.live-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 4px var(--accent-soft); }
.hero { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(275px, .55fr); gap: 18px; align-items: start; }
.record-card {
  position: relative; overflow: hidden; background: var(--surface); border: 1px solid var(--line);
  border-radius: calc(var(--radius) + 4px); padding: 30px 32px 26px; box-shadow: var(--shadow);
}
.record-card::before {
  content: ""; position: absolute; inset: 0 0 auto 0; height: 4px;
  background: linear-gradient(90deg, var(--accent), color-mix(in srgb, var(--accent) 25%, transparent));
}
.eyebrow { color: var(--accent); font-size: 11px; font-weight: 700; letter-spacing: .16em; text-transform: uppercase; }
h1, h2, h3, p { margin-top: 0; }
h1 { margin: 8px 0 8px; font-size: clamp(34px, 5vw, 46px); line-height: 1.05; letter-spacing: -.035em; font-weight: 650; }
.lede { color: var(--muted); max-width: 52ch; margin-bottom: 24px; }
.state-row { display: flex; align-items: center; gap: 9px; min-height: 28px; }
.state-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--muted); flex: 0 0 auto; }
.state-dot.recording { background: var(--danger); animation: breathe 1.6s ease-in-out infinite; }
.state-dot.probe { background: var(--accent); animation: breathe 1.2s ease-in-out infinite; }
.state-dot.done { background: var(--ok); }
@keyframes breathe { 0%, 100% { opacity: 1; } 50% { opacity: .35; } }
#job { font-size: 15px; }
.timer { margin-left: auto; color: var(--muted); font-family: var(--mono); font-size: 13px; font-variant-numeric: tabular-nums; }
.notice { min-height: 22px; margin: 7px 0 0; color: var(--danger); font-size: 13px; }
.actions { display: flex; flex-wrap: wrap; gap: 9px; margin-top: 14px; }
.btn {
  min-height: 46px; display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  padding: 11px 17px; border: 1px solid transparent; border-radius: 12px; font-weight: 600;
  font-size: 14px; line-height: 1; transition: background .16s ease, border-color .16s ease, transform .16s ease;
}
.btn:hover { transform: translateY(-1px); }
.btn:active { transform: translateY(0); }
.btn:disabled { opacity: .45; cursor: not-allowed; transform: none; }
.btn svg { width: 17px; height: 17px; flex: 0 0 auto; }
.btn.primary { background: var(--accent); color: #fff; box-shadow: 0 8px 18px rgba(31, 107, 88, .2); }
.btn.primary:hover { background: var(--accent-strong); }
.btn.danger { background: var(--danger-soft); color: var(--danger); border-color: color-mix(in srgb, var(--danger) 20%, transparent); }
.btn.ghost { background: transparent; color: var(--ink); border-color: var(--line); }
.btn.ghost:hover { background: var(--surface-2); }
.btn.small { min-height: 34px; padding: 7px 11px; font-size: 12px; border-radius: 9px; }
.consent { display: flex; align-items: center; gap: 8px; margin: 16px 0 0; color: var(--muted); font-size: 12.5px; }
.consent input { width: 16px; height: 16px; accent-color: var(--accent); }
.hint { color: var(--muted); font-size: 12px; margin: 12px 0 0; }
.steps { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 26px 0 0; padding-top: 18px; border-top: 1px solid var(--line); }
.step { display: flex; align-items: center; gap: 7px; color: var(--muted); font-size: 11.5px; }
.step-num {
  width: 23px; height: 23px; border-radius: 50%; border: 1px solid var(--line);
  display: grid; place-items: center; font-family: var(--mono); font-size: 10px; flex: 0 0 auto;
}
.step.active { color: var(--ink); font-weight: 600; }
.step.active .step-num { border-color: var(--accent); background: var(--accent); color: #fff; }
.side { display: grid; gap: 14px; }
.card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 20px; box-shadow: var(--shadow);
}
.side .card { box-shadow: var(--shadow); }
.card-head, .section-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.card-head h2, .section-head h2 { font-size: 16px; margin: 0; letter-spacing: -.01em; }
.section-head { margin-bottom: 15px; }
.badge { display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px; background: var(--surface-2); border: 1px solid var(--line); color: var(--muted); font-size: 11px; }
.badge.done, .pill.done { background: var(--accent-soft); color: var(--accent-strong); border-color: transparent; }
.badge.failed, .pill.failed { background: var(--danger-soft); color: var(--danger); border-color: transparent; }
.meta-list { margin: 14px 0 0; display: grid; gap: 10px; }
.meta-list div { display: grid; grid-template-columns: 64px 1fr; gap: 8px; }
.meta-list dt { color: var(--muted); font-size: 11px; padding-top: 2px; }
.meta-list dd { margin: 0; min-width: 0; font-size: 12.5px; overflow-wrap: anywhere; }
code, .mono { font-family: var(--mono); font-size: 11.5px; }
.empty { color: var(--muted); font-size: 13px; padding: 8px 0 2px; }
.probe-line { display: flex; gap: 7px; align-items: baseline; font-size: 12.5px; padding: 3px 0; }
.probe-line b { min-width: 34px; font-weight: 600; }
.probe-ok { color: var(--ok); font-weight: 700; }
.probe-bad { color: var(--danger); font-weight: 700; }
.probe-detail { color: var(--muted); font-size: 11.5px; overflow-wrap: anywhere; }
.result-card { margin-top: 18px; }
.result-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
.result-title { display: flex; align-items: center; gap: 10px; margin: 0 0 4px; }
.result-title h2 { margin: 0; font-size: 19px; }
.result-meta { color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
.tracks { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 16px; }
.track { background: var(--surface-2); border: 1px solid var(--line); border-radius: 13px; padding: 11px 12px 9px; min-width: 0; }
.track-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }
.track-label { font-size: 12.5px; font-weight: 650; display: inline-flex; align-items: center; gap: 6px; }
.track-label::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--accent); }
.track:nth-child(2) .track-label::before { background: #c98a3b; }
.track-note { color: var(--muted); font-size: 10.5px; white-space: nowrap; }
audio { display: block; width: 100%; height: 38px; margin: 2px 0 5px; accent-color: var(--accent); }
.track-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; color: var(--muted); font-size: 10.5px; }
.track-foot a { color: var(--muted); text-decoration: underline; text-underline-offset: 2px; }
.recording-list { display: grid; gap: 2px; }
.recording { border-top: 1px solid var(--line); padding: 12px 0 4px; }
.recording:first-child { border-top: 0; padding-top: 0; }
.recording summary {
  list-style: none; cursor: pointer; display: flex; align-items: center; justify-content: space-between;
  gap: 12px; padding: 3px 0; border-radius: 8px;
}
.recording summary::-webkit-details-marker { display: none; }
.recording summary::after { content: "＋"; color: var(--muted); font-size: 15px; }
.recording[open] summary::after { content: "－"; }
.recording-main { min-width: 0; }
.recording-title { font-size: 13.5px; font-weight: 600; display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.recording-sub { color: var(--muted); font-size: 11.5px; margin-top: 2px; overflow-wrap: anywhere; }
.recording-body { padding-top: 10px; }
.recording-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 9px; }
.verify-result { color: var(--ok); font-size: 11.5px; }
.verify-result.bad { color: var(--danger); }
.two-col { display: grid; grid-template-columns: 1.15fr .85fr; gap: 18px; margin-top: 18px; align-items: start; }
.sessions { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.sessions th, .sessions td { text-align: left; padding: 9px 4px; border-bottom: 1px solid var(--line); vertical-align: top; }
.sessions th { color: var(--muted); font-size: 10.5px; letter-spacing: .05em; text-transform: uppercase; font-weight: 600; }
.sessions tr:last-child td { border-bottom: 0; }
.pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 10.5px; background: var(--surface-2); border: 1px solid var(--line); color: var(--muted); white-space: nowrap; }
.upload-card details summary { cursor: pointer; color: var(--accent); font-size: 13px; font-weight: 600; }
.upload-card form { margin-top: 14px; display: grid; gap: 9px; }
.upload-card label { color: var(--muted); font-size: 11.5px; }
.upload-card input[type=text], .upload-card input[type=file] {
  width: 100%; padding: 10px; border: 1px solid var(--line); border-radius: 10px;
  background: var(--surface-2); color: var(--ink); font-size: 13px;
}
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }
.footer { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; color: var(--muted); font-size: 11px; padding-top: 24px; }
.toast {
  position: fixed; left: 50%; bottom: 24px; transform: translate(-50%, 12px); z-index: 20;
  max-width: min(440px, calc(100% - 32px)); padding: 11px 15px; border-radius: 12px;
  background: var(--ink); color: var(--bg); box-shadow: var(--shadow); font-size: 13px;
  opacity: 0; pointer-events: none; transition: opacity .18s ease, transform .18s ease;
}
.toast.show { opacity: 1; transform: translate(-50%, 0); }
/* 旧页面（会话详情/跨场分析）继续复用这些基础类。 */
.muted { color: var(--muted); }
pre { white-space: pre-wrap; word-break: break-word; font-size: 12px; background: var(--surface-2); padding: 12px; border-radius: 10px; overflow: auto; }
.file { padding: 9px 0; border-bottom: 1px solid var(--line); }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.status { line-height: 1.8; }
.ok { color: var(--ok); font-weight: 600; }
.bad { color: var(--danger); font-weight: 600; }
@media (max-width: 860px) {
  .shell { width: min(100% - 24px, 680px); padding-top: 14px; }
  .topbar { padding-bottom: 16px; }
  .hero, .two-col { grid-template-columns: 1fr; }
  .record-card { padding: 23px 20px 20px; }
  .tracks { grid-template-columns: 1fr; }
  .steps { grid-template-columns: repeat(2, 1fr); row-gap: 10px; }
  .topbar-note { display: none; }
}
@media (max-width: 440px) {
  .actions .btn { flex: 1 1 100%; }
  .form-grid { grid-template-columns: 1fr; }
  h1 { font-size: 36px; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; }
}
"""

INDEX_BODY = r"""
<div class="shell">
  <header class="topbar">
    <a class="brand" href="/" aria-label="回到录音首页">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <path d="M4 12h2l2-5 3 10 2-7 2 4h5"/>
        </svg>
      </span>
      <span><strong>面试录音</strong><small>本地 · 私密</small></span>
    </a>
    <span class="topbar-note"><span class="live-dot"></span>只在本机运行</span>
  </header>

  <main>
    <section class="hero">
      <div class="record-card">
        <div class="eyebrow">Recording desk</div>
        <h1>面试录音</h1>
        <p class="lede">先自检环境，再开始录音。录完直接在这里试听、下载，不用去文件夹里翻。</p>

        <div class="state-row">
          <span class="state-dot" id="state-dot"></span>
          <strong id="job">读取中…</strong>
          <span class="timer" id="elapsed">00:00</span>
        </div>
        <p class="notice" id="msg" role="status" aria-live="polite"></p>

        <div class="actions">
          <button class="btn primary" id="btn-start" type="button">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5" fill="currentColor" stroke="none"/></svg>
            开始录音
          </button>
          <button class="btn danger" id="btn-stop" type="button" disabled>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>
            停止录音
          </button>
          <button class="btn ghost" id="btn-probe" type="button">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 12h3l2-5 3 10 2-6 2 3h4"/></svg>
            设备自检
          </button>
        </div>

        <label class="consent"><input type="checkbox" id="consent"> 我已告知面试官，并确认当地法律允许录音</label>
        <p class="hint">使用 Windows 默认输出回环和默认麦克风。开始录音前，先让如流/会议出声并正常说话。</p>

        <div class="steps" aria-label="录音流程">
          <div class="step active" data-step="probe"><span class="step-num">01</span>自检</div>
          <div class="step" data-step="record"><span class="step-num">02</span>录音</div>
          <div class="step" data-step="listen"><span class="step-num">03</span>试听</div>
          <div class="step" data-step="analyze"><span class="step-num">04</span>复盘</div>
        </div>
      </div>

      <aside class="side">
        <div class="card">
          <div class="card-head"><h2>当前状态</h2><span class="badge" id="status-badge">空闲</span></div>
          <dl class="meta-list">
            <div><dt>输出</dt><dd><code id="out">—</code></dd></div>
            <div><dt>时长</dt><dd id="elapsed-side">—</dd></div>
            <div><dt>服务</dt><dd>127.0.0.1:8765</dd></div>
          </dl>
        </div>
        <div class="card">
          <div class="card-head"><h2>最近自检</h2></div>
          <div id="probe"><div class="empty">还没有自检。</div></div>
        </div>
      </aside>
    </section>

    <section class="card result-card hidden" id="just-recorded" aria-live="polite"></section>

    <section class="card" style="margin-top:18px">
      <div class="section-head">
        <div><div class="eyebrow">Library</div><h2>最近录音</h2></div>
        <span class="muted">展开即可试听</span>
      </div>
      <div class="recording-list" id="recent"><div class="empty">加载中…</div></div>
    </section>

    <div class="two-col">
      <section class="card">
        <div class="card-head"><h2>最近会话</h2><a href="/cross">跨场共性分析</a></div>
        <table class="sessions" style="margin-top:10px">
          <thead><tr><th>会话</th><th>状态</th></tr></thead>
          <tbody><!--SESSIONS--></tbody>
        </table>
      </section>

      <section class="card upload-card">
        <div class="card-head"><h2>手机文件上传</h2><span class="badge">可选</span></div>
        <p class="muted" style="font-size:12px;margin:8px 0 0">手机和电脑同一 Wi-Fi 时，用手机浏览器打开本机局域网地址；上传后自动转写分析。</p>
        <details>
          <summary>打开上传表单</summary>
          <form action="/upload" method="post" enctype="multipart/form-data">
            <label>录音 / 视频 / 转录 JSON</label>
            <input type="file" name="file" accept="audio/*,video/*,.json,.txt,.md" required>
            <div class="form-grid">
              <div><label>公司</label><input type="text" name="company" placeholder="可选"></div>
              <div><label>岗位</label><input type="text" name="role" placeholder="可选"></div>
            </div>
            <label>轮次</label><input type="text" name="round" placeholder="可选，如 二面">
            <button class="btn primary" type="submit">上传并分析</button>
          </form>
        </details>
      </section>
    </div>

    <footer class="footer">
      <span>录音默认保存在本机 <code>data/raw/</code>；不会自动上传。</span>
      <span>录音前请确认知情同意。</span>
    </footer>
  </main>
</div>
<div class="toast" id="toast" role="status" aria-live="polite"></div>

<script>
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
  const fmt = (sec) => {
    sec = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return (h ? String(h).padStart(2, "0") + ":" : "") + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
  };
  const labels = {probe: "设备自检中", recording: "录音中", stopping: "正在停止", analyzing: "分析中"};
  let recentSig = "";
  let recordSig = "";
  let toastTimer = 0;

  function toast(message) {
    const el = $("toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 3600);
  }

  async function post(url, data) {
    const res = await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/x-www-form-urlencoded"},
      body: new URLSearchParams(data || {})
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || res.statusText);
    return body;
  }

  async function act(fn) {
    $("msg").textContent = "";
    try { await fn(); } catch (e) { $("msg").textContent = e.message || String(e); toast(e.message || String(e)); }
    await refresh();
  }

  function setStep(name) {
    document.querySelectorAll(".step").forEach((el) => {
      el.classList.toggle("active", el.dataset.step === name);
    });
  }

  function buildPlayer(track) {
    const files = track.files || [];
    const box = document.createElement("div");
    box.className = "track";
    box.innerHTML = '<div class="track-head"><span class="track-label">' + esc(track.label || track.kind) +
      '</span><span class="track-note">' + files.length + ' 段</span></div>';
    if (!files.length) return box;
    const audio = document.createElement("audio");
    audio.controls = true;
    audio.preload = "metadata";
    audio.setAttribute("aria-label", (track.label || track.kind) + "录音");
    audio.src = files[0].url;
    let index = 0;
    const note = document.createElement("div");
    note.className = "track-foot";
    const state = document.createElement("span");
    const download = document.createElement("a");
    download.href = files[0].url;
    download.download = files[0].name;
    download.textContent = "下载本段";
    download.addEventListener("click", () => { download.href = files[index].url; download.download = files[index].name; });
    function sync() {
      state.textContent = files.length > 1 ? ("第 " + (index + 1) + " / " + files.length + " 段") : "";
      download.href = files[index].url;
      download.download = files[index].name;
    }
    audio.addEventListener("ended", () => {
      if (index + 1 < files.length) {
        index += 1;
        audio.src = files[index].url;
        sync();
        audio.play().catch(() => {});
      }
    });
    sync();
    note.appendChild(state);
    note.appendChild(download);
    box.appendChild(audio);
    box.appendChild(note);
    return box;
  }

  function trackBlock(tracks) {
    const wrap = document.createElement("div");
    wrap.className = "tracks";
    (tracks || []).forEach((t) => wrap.appendChild(buildPlayer(t)));
    return wrap;
  }

  function renderRecord(record) {
    const section = $("just-recorded");
    if (!record || !(record.tracks || []).length) {
      section.classList.add("hidden");
      recordSig = "";
      return;
    }
    const sig = JSON.stringify(record);
    if (sig === recordSig) return;
    recordSig = sig;
    section.classList.remove("hidden");
    section.innerHTML = "";
    const top = document.createElement("div");
    top.className = "result-top";
    top.innerHTML = '<div><div class="eyebrow">Saved</div><div class="result-title"><h2>刚刚录完</h2><span class="badge done">已保存</span></div>' +
      '<div class="result-meta">' + fmt(record.duration_sec) + ' · <code>' + esc(record.out || record.name) + '</code></div></div>';
    const link = document.createElement("a");
    link.className = "btn small ghost";
    link.href = "#recent";
    link.textContent = "查看全部录音";
    top.appendChild(link);
    section.appendChild(top);
    section.appendChild(trackBlock(record.tracks));
  }

  function renderRecent(rows) {
    const root = $("recent");
    const sig = JSON.stringify(rows || []);
    if (sig === recentSig) return;
    recentSig = sig;
    root.innerHTML = "";
    if (!rows || !rows.length) {
      root.innerHTML = '<div class="empty">还没有录音。开始录第一场后，这里会出现可试听的音频。</div>';
      return;
    }
    rows.forEach((row, idx) => {
      const details = document.createElement("details");
      details.className = "recording";
      if (idx === 0) details.open = true;
      const summary = document.createElement("summary");
      summary.innerHTML = '<div class="recording-main"><div class="recording-title">' + esc(row.started_at || row.name) +
        ' <span class="badge">' + fmt(row.duration_sec) + '</span></div>' +
        '<div class="recording-sub">' + esc(row.name) + ' · 对方 ' + (row.system_files || 0) + ' 段 · 我 ' + (row.mic_files || 0) + ' 段</div></div>';
      details.appendChild(summary);
      const body = document.createElement("div");
      body.className = "recording-body";
      body.appendChild(trackBlock(row.tracks));
      const actions = document.createElement("div");
      actions.className = "recording-actions";
      const verify = document.createElement("button");
      verify.className = "btn small ghost";
      verify.type = "button";
      verify.textContent = "校验录音";
      const result = document.createElement("span");
      result.className = "verify-result";
      verify.addEventListener("click", async () => {
        verify.disabled = true;
        result.className = "verify-result";
        result.textContent = "校验中…";
        try {
          const v = await post("/api/verify", {prefix: row.name});
          result.className = "verify-result " + (v.passed ? "" : "bad");
          result.textContent = v.passed ? "校验通过：两轨都有声音" : ("校验失败：" + (v.reasons || []).join("；"));
        } catch (e) {
          result.className = "verify-result bad";
          result.textContent = e.message || String(e);
        } finally {
          verify.disabled = false;
        }
      });
      actions.appendChild(verify);
      actions.appendChild(result);
      body.appendChild(actions);
      details.appendChild(body);
      root.appendChild(details);
    });
  }

  function renderProbe(p) {
    const root = $("probe");
    if (!p) { root.innerHTML = '<div class="empty">还没有自检。</div>'; return; }
    const sys = p.system || {}, mic = p.mic || {};
    const value = (v) => v == null ? "—" : Number(v).toFixed(1) + " dBFS";
    const html = '<div class="probe-line"><b>结果</b><span class="' + (p.passed ? "probe-ok" : "probe-bad") + '">' +
      (p.passed ? "通过" : "未通过") + '</span></div>' +
      '<div class="probe-line"><b>对方</b><span class="probe-detail">' + esc(sys.name || "未选择") + ' · ' + value(sys.rms_dbfs) + '</span></div>' +
      '<div class="probe-line"><b>麦克风</b><span class="probe-detail">' + esc(mic.name || "未选择") + ' · ' + value(mic.rms_dbfs) + '</span></div>' +
      ((p.reasons || []).length ? '<div class="probe-line"><b>问题</b><span class="probe-bad">' + esc(p.reasons.join("；")) + '</span></div>' : "") +
      ((p.warnings || []).length ? '<div class="probe-line"><b>注意</b><span class="probe-detail">' + esc(p.warnings.join("；")) + '</span></div>' : "");
    root.innerHTML = html;
  }

  async function refresh() {
    let s;
    try {
      s = await (await fetch("/api/status")).json();
    } catch (e) {
      $("job").textContent = "无法连接本地服务";
      return;
    }
    const busy = !!s.job;
    $("job").textContent = labels[s.job] || "空闲";
    $("status-badge").textContent = labels[s.job] || "空闲";
    $("status-badge").className = "badge " + (s.job === "recording" ? "failed" : (s.job ? "done" : ""));
    $("state-dot").className = "state-dot " + (s.job === "recording" ? "recording" : (s.job ? "probe" : (s.record ? "done" : "")));
    $("out").textContent = s.out || "—";
    $("elapsed").textContent = fmt(s.elapsed);
    $("elapsed-side").textContent = s.elapsed ? fmt(s.elapsed) : "—";
    $("msg").textContent = s.error || "";
    $("btn-start").disabled = busy;
    $("btn-stop").disabled = s.job !== "recording";
    $("btn-probe").disabled = busy;
    if (s.job === "recording") setStep("record");
    else if (s.record) setStep("listen");
    else setStep("probe");
    renderProbe(s.probe);
    renderRecord(s.record);
    renderRecent(s.recent);
  }

  $("btn-probe").addEventListener("click", () => act(() => post("/api/probe", {seconds: "10"})));
  $("btn-start").addEventListener("click", () => {
    if (!$("consent").checked) {
      $("msg").textContent = "请先确认已告知并同意录音。";
      $("consent").focus();
      toast("先勾选知情同意，再开始录音");
      return;
    }
    act(() => post("/api/record/start", {consent: "1"}));
  });
  $("btn-stop").addEventListener("click", () => act(() => post("/api/record/stop")));

  refresh();
  setInterval(refresh, 1500);
})();
</script>
"""
