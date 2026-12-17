"""Web 控制台的前端资源（CSS + HTML + 原生 JS）。

保持零构建：FastAPI 直接返回这段 HTML。设计目标是“面试当天不误操作”：
一个主按钮、一个停止按钮、最近录音直接可试听，不把用户丢进文件夹。
"""

from .ui_theme import RAIL_CSS, SPA_JS

PAGE_CSS = r"""
:root {
  color-scheme: light;
  --bg: #f3f0e8;
  --surface: #fffdf8;
  --surface-soft: #faf7ef;
  --ink: #1b211e;
  --muted: #67746e;
  --line: #e3ddd1;
  --accent: #0d6b5f;
  --accent-strong: #084f46;
  --accent-soft: #e6f2ee;
  --danger: #b42318;
  --danger-soft: #fef3f2;
  --ok: #0b6b5a;
  --shadow: 0 10px 30px rgba(35, 40, 34, .06);
  --radius: 16px;
  --mono: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif;
  font-size: 15px;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
button, input { font: inherit; }
button { cursor: pointer; touch-action: manipulation; }
button:focus-visible, a:focus-visible, input:focus-visible, summary:focus-visible, audio:focus-visible, .prange:focus-visible {
  outline: 3px solid rgba(15, 118, 110, .35);
  outline-offset: 2px;
}
.hidden { display: none !important; }
.muted { color: var(--muted); }
.small { font-size: 12px; }
.mono { font-family: var(--mono); }
code { font-family: var(--mono); font-size: 12px; overflow-wrap: anywhere; }

/* 顶层布局 */
.app { width: min(1100px, calc(100% - 40px)); margin: 0 auto; padding: 0 0 48px; }
.topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px 18px; flex-wrap: wrap;
  min-height: 68px; border-bottom: 1px solid var(--line);
}
.brand { display: inline-flex; align-items: center; gap: 10px; color: var(--ink); }
.brand:hover { text-decoration: none; }
.brand-mark {
  width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center;
  background: var(--accent); color: #fff;
}
.brand-mark svg { width: 19px; height: 19px; }
.brand-copy { display: grid; line-height: 1.2; }
.brand-copy strong { font-size: 15px; letter-spacing: -.01em; }
.brand-copy small { color: var(--muted); font-size: 11px; margin-top: 3px; }
.nav { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; }
.nav a {
  color: var(--muted); font-size: 13px; padding: 8px 10px; border-radius: 8px;
}
.nav a:hover { color: var(--ink); background: var(--surface); text-decoration: none; }
.nav a.active { color: var(--accent); background: var(--accent-soft); font-weight: 700; }
.privacy {
  display: inline-flex; align-items: center; gap: 6px; margin-left: 10px;
  color: var(--muted); font-size: 12px; white-space: nowrap;
}
.privacy-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }

.main { padding-top: 22px; }
.hero { display: grid; grid-template-columns: minmax(0, 1fr) 330px; gap: 16px; align-items: start; }
.record-card, .side-card, .section-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  box-shadow: var(--shadow);
}
.record-card { padding: 24px 26px 20px; }
.card-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.status {
  display: inline-flex; align-items: center; gap: 7px; padding: 5px 10px;
  border-radius: 999px; background: var(--surface-soft); color: var(--muted);
  font-size: 12px; font-weight: 600;
}
.status::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--muted); }
.status.rec { background: var(--danger-soft); color: var(--danger); }
.status.rec::before { background: var(--danger); }
.status.busy { background: var(--accent-soft); color: var(--accent-strong); }
.status.busy::before { background: var(--accent); }
.status.done { background: var(--accent-soft); color: var(--ok); }
.status.done::before { background: var(--ok); }
.state-note { color: var(--muted); font-size: 12px; text-align: right; }
.timer {
  font-family: var(--mono); font-variant-numeric: tabular-nums; font-size: 54px;
  line-height: 1.05; letter-spacing: -.05em; margin: 25px 0 3px; color: var(--ink);
}
.timer-label { color: var(--muted); font-size: 12px; margin-bottom: 20px; }
.record-actions { display: flex; gap: 10px; }
.btn {
  min-height: 44px; display: inline-flex; align-items: center; justify-content: center; gap: 7px;
  padding: 10px 15px; border: 1px solid transparent; border-radius: 10px;
  background: var(--surface); color: var(--ink); font-weight: 600; font-size: 14px;
  transition: background .15s ease, border-color .15s ease, color .15s ease, transform .1s ease;
}
.btn:hover { background: var(--surface-soft); }
.btn:active { transform: translateY(1px); }
.btn:disabled { opacity: .45; cursor: not-allowed; transform: none; }
.btn svg { width: 17px; height: 17px; flex: 0 0 auto; }
.btn.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
.btn.primary:hover { background: var(--accent-strong); border-color: var(--accent-strong); }
.btn.danger { background: var(--danger-soft); color: var(--danger); border-color: #fecdca; }
.btn.danger:hover { background: #fee4e2; }
.btn.ghost { border-color: var(--line); color: var(--ink); }
.btn.big { min-height: 52px; font-size: 15px; flex: 1; }
.btn.small { min-height: 32px; padding: 6px 10px; font-size: 12px; border-radius: 8px; }
.consent {
  display: flex; align-items: flex-start; gap: 8px; margin-top: 16px;
  color: var(--muted); font-size: 12.5px; line-height: 1.45; cursor: pointer;
}
.consent input { width: 16px; height: 16px; margin-top: 1px; accent-color: var(--accent); flex: 0 0 auto; }
.form-error { min-height: 20px; margin: 8px 0 0; color: var(--danger); font-size: 12.5px; }
.divider { height: 1px; background: var(--line); margin: 18px 0 14px; }
.probe-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.probe-summary { color: var(--muted); font-size: 12.5px; text-align: right; }
.probe-summary strong { color: var(--ink); }
.probe-ok { color: var(--ok); font-weight: 600; }
.probe-bad { color: var(--danger); font-weight: 600; }

.side { display: grid; gap: 12px; }
.side-card { padding: 18px 18px 16px; }
.side-card h2, .section-head h2 { margin: 0; font-size: 14px; letter-spacing: -.01em; }
.steps { list-style: none; margin: 13px 0 0; padding: 0; display: grid; gap: 11px; }
.steps li { display: flex; gap: 9px; color: var(--muted); font-size: 12.5px; }
.step-num {
  width: 20px; height: 20px; flex: 0 0 auto; display: grid; place-items: center;
  border: 1px solid var(--line); border-radius: 50%; font-family: var(--mono); font-size: 10px;
}
.steps b { color: var(--ink); font-weight: 600; }
.side-card .out { display: block; margin-top: 10px; color: var(--muted); font-size: 11px; }

.section-card { margin-top: 16px; padding: 18px 20px 14px; }
.section-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
.section-head .muted { font-size: 12px; }
.recent-list { display: grid; }
.recording { border-top: 1px solid var(--line); }
.recording:first-child { border-top: 0; }
.recording.newest { background: #f8fdfb; margin: 0 -8px; padding: 0 8px; border-radius: 10px; border-top-color: transparent; box-shadow: inset 3px 0 0 var(--accent); }
.recording summary {
  list-style: none; display: flex; align-items: center; justify-content: space-between;
  gap: 14px; min-height: 58px; padding: 10px 4px; cursor: pointer; border-radius: 8px;
}
.recording summary::-webkit-details-marker { display: none; }
.recording summary:hover { background: var(--surface-soft); }
.rec-main { min-width: 0; display: grid; gap: 3px; }
.rec-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13.5px; font-weight: 600; }
.rec-sub { color: var(--muted); font-size: 11.5px; overflow-wrap: anywhere; }
.rec-warn { color: var(--danger); font-size: 11px; line-height: 1.55; margin-top: 2px; }
.rec-side { display: flex; align-items: center; gap: 10px; flex: 0 0 auto; }
.rec-duration { color: var(--muted); font-family: var(--mono); font-size: 11.5px; }
.chevron { color: var(--muted); font-size: 16px; transition: transform .15s ease; }
.recording[open] .chevron { transform: rotate(180deg); }
.rec-body { padding: 2px 4px 14px; }
.tracks { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.track { border: 1px solid var(--line); border-radius: 10px; padding: 10px 11px 8px; min-width: 0; background: var(--surface); }
.track-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 7px; }
.track-label { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; }
.track-label::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--accent); }
.track:nth-child(2) .track-label::before { background: #b54708; }
.track-note { color: var(--muted); font-size: 10.5px; white-space: nowrap; }
audio { width: 100%; height: 36px; display: block; }
.player { display: grid; grid-template-columns: 34px 42px minmax(0, 1fr) 42px; align-items: center; gap: 7px; margin: 1px 0 7px; }
.pbtn {
  width: 34px; height: 34px; padding: 0; border: 0; border-radius: 50%;
  display: grid; place-items: center; color: #fff; background: var(--accent);
  box-shadow: 0 2px 6px rgba(15, 118, 110, .2);
}
.pbtn:hover { background: var(--accent-strong); }
.pbtn svg { width: 15px; height: 15px; }
.ptime { color: var(--muted); font-family: var(--mono); font-size: 10px; text-align: center; font-variant-numeric: tabular-nums; }
.prange {
  --p: 0%; width: 100%; height: 18px; margin: 0; padding: 0; appearance: none;
  -webkit-appearance: none; background: transparent; cursor: pointer;
}
.prange::-webkit-slider-runnable-track {
  height: 4px; border-radius: 2px;
  background: linear-gradient(to right, var(--accent) var(--p), var(--line) var(--p));
}
.prange::-webkit-slider-thumb {
  -webkit-appearance: none; width: 12px; height: 12px; margin-top: -4px;
  border: 2px solid var(--accent); border-radius: 50%; background: #fff;
  box-shadow: 0 1px 3px rgba(16, 24, 40, .2);
}
.prange::-moz-range-track { height: 4px; border-radius: 2px; background: var(--line); }
.prange::-moz-range-progress { height: 4px; border-radius: 2px; background: var(--accent); }
.prange::-moz-range-thumb { width: 8px; height: 8px; border: 2px solid var(--accent); border-radius: 50%; background: #fff; }
.track-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 22px; color: var(--muted); font-size: 10.5px; }
.track-foot a { color: var(--muted); }
.rec-actions { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; margin-top: 10px; }
.verify-result { color: var(--ok); font-size: 11.5px; }
.verify-result.bad { color: var(--danger); }
.empty { color: var(--muted); font-size: 13px; padding: 12px 0; }

.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 16px; align-items: start; }
.table { width: 100%; border-collapse: collapse; font-size: 12.5px; margin-top: 6px; }
.table th, .table td { text-align: left; padding: 9px 4px; border-bottom: 1px solid var(--line); vertical-align: top; }
.table th { color: var(--muted); font-size: 11px; font-weight: 600; }
.table tr:last-child td { border-bottom: 0; }
.pill { display: inline-block; padding: 2px 8px; border-radius: 999px; background: var(--surface-soft); color: var(--muted); font-size: 10.5px; white-space: nowrap; }
.pill.done { background: var(--accent-soft); color: var(--ok); }
.pill.failed { background: var(--danger-soft); color: var(--danger); }
.upload-card details summary { cursor: pointer; color: var(--accent); font-size: 12.5px; font-weight: 600; margin-top: 8px; }
.upload-card form { margin-top: 12px; display: grid; gap: 8px; }
.upload-card label { color: var(--muted); font-size: 11.5px; }
.upload-card input[type=text], .upload-card input[type=file] {
  width: 100%; min-height: 40px; padding: 8px 10px; border: 1px solid var(--line);
  border-radius: 8px; background: var(--surface); color: var(--ink); font-size: 12.5px;
}
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.footer { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; color: var(--muted); font-size: 11px; padding-top: 22px; }
.toast {
  position: fixed; left: 50%; bottom: 22px; z-index: 50; max-width: min(440px, calc(100% - 28px));
  transform: translate(-50%, 10px); opacity: 0; pointer-events: none;
  background: var(--ink); color: #fff; border-radius: 10px; padding: 10px 14px;
  box-shadow: 0 12px 30px rgba(16, 24, 40, .2); font-size: 13px;
  transition: opacity .18s ease, transform .18s ease;
}
.toast.show { opacity: 1; transform: translate(-50%, 0); }

/* 会话 / 跨场页继续用的基础样式 */
.shell { width: min(900px, calc(100% - 36px)); margin: 0 auto; padding: 24px 0 48px; }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 20px; box-shadow: var(--shadow); }
.eyebrow { color: var(--accent); font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
.file { padding: 9px 0; border-bottom: 1px solid var(--line); }
pre { white-space: pre-wrap; word-break: break-word; font-size: 12px; background: var(--surface-soft); padding: 12px; border-radius: 8px; overflow: auto; }

@media (max-width: 900px) {
  .app { width: min(100% - 24px, 680px); }
  .hero, .two-col { grid-template-columns: 1fr; }
  .side { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 620px) {
  .topbar { min-height: 58px; flex-wrap: wrap; padding: 10px 0; gap: 8px; }
  .nav { width: 100%; flex-wrap: wrap; gap: 4px; }
  .nav a {
    display: inline-flex; align-items: center; min-height: 36px;
    padding: 6px 9px; border: 1px solid var(--line); background: var(--surface);
  }
  .privacy { margin-left: auto; }
  .record-card { padding: 20px 18px 16px; }
  .timer { font-size: 46px; margin-top: 20px; }
  .side { grid-template-columns: 1fr; }
  .tracks { grid-template-columns: 1fr; }
  .form-grid { grid-template-columns: 1fr; }
  .record-actions { flex-direction: column; }
  .btn.big { width: 100%; flex: none; }
  .recording.newest { margin: 0; padding: 0; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; }
}

/* 与面试库/报告页一致：左侧固定导航 */
.app { display: grid; grid-template-columns: 232px minmax(0, 1fr); width: auto; max-width: none; margin: 0; padding: 0; min-height: 100vh; }
.rail {
  position: sticky; top: 0; align-self: start; height: 100vh; padding: 26px 18px 20px;
  background: #17211d; color: #eef3ef; display: flex; flex-direction: column; gap: 28px;
}
.rail .brand { color: #fff; font-weight: 700; letter-spacing: .02em; }
.rail .brand:hover { text-decoration: none; }
.rail .brand-copy strong { color: #fff; }
.rail .brand-copy small { color: #aebdb6; }
.rail .nav { display: flex; flex-direction: column; flex-wrap: nowrap; align-items: stretch; width: auto; gap: 4px; }
.rail .nav a {
  display: flex; align-items: center; justify-content: flex-start; width: 100%; gap: 9px; padding: 10px 12px; border: 0;
  border-radius: 10px; background: transparent; color: #c9d6d0; font-size: 14px; white-space: nowrap;
}
.rail .nav a:hover { background: rgba(255,255,255,.07); color: #fff; text-decoration: none; }
.rail .nav a.active { background: rgba(13,107,95,.35); color: #fff; font-weight: 600; }
.rail .nav svg { width: 17px; height: 17px; opacity: .8; flex: none; }
.rail-foot { margin-top: auto; color: #91a39b; font-size: 12px; line-height: 1.6; border-top: 1px solid rgba(255,255,255,.1); padding-top: 14px; }
.main { min-width: 0; padding: 30px 38px 64px; }
@media (max-width: 960px) {
  .app { display: grid; grid-template-columns: 1fr; width: auto; margin: 0; }
  .rail { position: static; height: auto; padding: 14px 16px; flex-direction: row; align-items: center; gap: 12px; overflow-x: auto; }
  .rail .brand { flex: none; }
  .rail .brand-copy small { display: none; }
  .rail .nav { flex-direction: row; flex-wrap: nowrap; align-items: center; width: auto; margin-left: auto; }
  .rail .nav a { width: auto; padding: 8px 10px; font-size: 13px; }
  .rail-foot { display: none; }
  .main { padding: 20px 16px 48px; }
}

/* 工作台：与面试库/报告页共用同一套纸张、墨色和间距 */
.wb-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 18px; margin: 0 0 24px; }
.wb-eyebrow { margin-bottom: 5px; color: var(--gold); font-size: 11px; font-weight: 700; letter-spacing: .16em; text-transform: uppercase; }
.wb-head h1 { margin: 0 0 6px; color: var(--ink); font-family: Georgia, "Songti SC", "SimSun", serif; font-size: 30px; font-weight: 600; line-height: 1.25; letter-spacing: -.01em; }
.wb-sub { max-width: 68ch; margin: 0; color: var(--muted); font-size: 13px; line-height: 1.65; }
.wb-head-link { flex: none; padding-bottom: 4px; color: var(--accent); font-size: 13px; white-space: nowrap; }
.wb-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(280px, .78fr); gap: 18px; align-items: start; }
.wb-card { padding: 20px 22px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); }
.wb-card h2 { margin: 0; color: var(--ink); font-size: 15px; font-weight: 600; line-height: 1.35; letter-spacing: .01em; }
.wb-card-head, .wb-section-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.wb-section-head { align-items: center; margin-bottom: 12px; }
.wb-muted { margin: 6px 0 0; color: var(--muted); font-size: 12.5px; line-height: 1.65; }
.wb-pill { display: inline-flex; align-items: center; gap: 5px; flex: none; padding: 3px 9px; border-radius: 99px; background: #eef2ef; color: #4a5a53; font-size: 11.5px; font-weight: 500; white-space: nowrap; }
.wb-pill::before { width: 6px; height: 6px; border-radius: 50%; background: currentColor; opacity: .7; content: ""; }
.wb-pill.muted { background: var(--surface-soft); color: var(--muted); }
.wb-pill.muted::before { display: none; }
.wb-pill.rec { background: var(--danger-soft); color: var(--danger); }
.wb-pill.busy { background: var(--accent-soft); color: var(--accent-strong); }
.wb-pill.done { background: var(--accent-soft); color: var(--ok); }
.wb-timer-row { display: flex; align-items: center; gap: 18px; margin: 22px 0 18px; padding: 15px 17px; background: var(--surface-soft); border: 1px solid var(--line); border-radius: 14px; }
.wb-timer { color: var(--ink); font-family: var(--mono); font-size: 46px; font-variant-numeric: tabular-nums; line-height: 1; letter-spacing: -.02em; }
.wb-timer-meta { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
.wb-timer-meta strong { color: var(--ink); font-size: 13px; font-weight: 600; }
.wb-timer-meta span { color: var(--muted); font-size: 12px; line-height: 1.5; }
.wb-actions { display: flex; flex-wrap: wrap; gap: 10px; }
.wb-actions .btn { flex: 1 1 0; min-height: 40px; padding: 0 14px; border-radius: 10px; font-size: 13px; font-weight: 600; }
.wb-actions .btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.wb-actions .btn.primary:hover { background: var(--accent-strong); border-color: var(--accent-strong); }
.wb-actions .btn.danger { background: var(--danger-soft); border-color: #efd2cc; color: var(--danger); }
.wb-actions .btn.danger:hover { background: #fbe5e1; }
.wb-consent { display: flex; align-items: flex-start; gap: 9px; margin-top: 14px; color: var(--muted); font-size: 13px; line-height: 1.6; }
.wb-consent input { flex: none; width: 16px; height: 16px; margin-top: 2px; accent-color: var(--accent); }
.wb-error { min-height: 18px; margin: 8px 0 0; color: var(--danger); font-size: 12.5px; line-height: 1.5; }
.wb-divider { margin: 14px 0; border-top: 1px solid var(--line); }
.wb-probe-row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
.wb-probe-row .btn { min-height: 40px; padding: 0 14px; border-radius: 10px; font-size: 13px; }
.wb-probe-result { color: var(--muted); font-size: 12px; line-height: 1.5; }
.wb-side { display: flex; flex-direction: column; gap: 14px; }
.wb-side-card { padding: 20px 22px; }
.wb-side-card h2 { margin-bottom: 12px; }
.wb-steps { display: grid; gap: 12px; margin: 0; padding: 0; list-style: none; }
.wb-steps li { display: flex; align-items: flex-start; gap: 10px; color: var(--muted); font-size: 12.5px; line-height: 1.65; }
.wb-steps li > span { display: grid; place-items: center; flex: none; width: 22px; height: 22px; border-radius: 50%; background: var(--accent-soft); color: var(--accent-strong); font-size: 11px; font-weight: 700; }
.wb-steps p { margin: 0; }
.wb-out { display: block; margin-top: 10px; padding: 9px 10px; background: var(--surface-soft); border: 1px solid var(--line); border-radius: 9px; color: var(--ink); font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
.wb-recent { margin-top: 18px; }
.wb-small-link { flex: none; color: var(--accent); font-size: 12px; }
.wb-recent .recording { margin-top: 10px; padding: 0; overflow: hidden; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); }
.wb-recent .recording:first-child { margin-top: 0; }
.wb-recent .recording.newest { margin: 0; padding: 0; background: var(--surface); border-color: #bad9d2; box-shadow: inset 3px 0 0 var(--accent); }
.wb-recent .recording summary { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 16px 18px; }
.wb-recent .recording summary:hover { background: rgba(13, 107, 95, .04); }
.wb-recent .rec-title { color: var(--ink); font-size: 13px; font-weight: 600; }
.wb-recent .rec-sub { margin-top: 5px; color: var(--muted); font-size: 12px; line-height: 1.5; }
.wb-recent .rec-side { display: flex; align-items: center; gap: 8px; flex: none; color: var(--muted); font-size: 12px; }
.wb-recent .rec-body { padding: 0 14px 14px; }
.wb-recent .rec-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 10px; }
.wb-recent .btn { min-height: 34px; padding: 6px 11px; border-radius: 8px; font-size: 12px; }
.wb-recent .empty { padding: 18px; color: var(--muted); font-size: 13px; text-align: center; border: 1px dashed var(--line); border-radius: 12px; }
.wb-recent .tracks { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.wb-recent .track { padding: 12px; background: var(--surface); border: 1px solid var(--line); border-radius: 11px; }
.wb-recent .track-label { color: var(--ink); font-size: 12.5px; font-weight: 600; }
.wb-recent .player { margin: 8px 0 6px; }
.wb-recent .track-foot { color: var(--muted); font-size: 11px; }
.wb-two { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(280px, .78fr); gap: 18px; align-items: start; margin-top: 18px; }
.wb-table th, .wb-table td { padding: 11px 4px; }
.wb-table td { font-size: 12.5px; }
.wb-upload details { margin-top: 12px; }
.wb-upload summary { color: var(--accent); cursor: pointer; font-size: 12.5px; }
.wb-upload form { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); }
.wb-upload label { display: block; margin-top: 10px; color: var(--muted); font-size: 12px; }
.wb-upload input[type="text"], .wb-upload input[type="file"] { width: 100%; margin-top: 5px; padding: 9px 10px; background: var(--surface); border: 1px solid var(--line); border-radius: 8px; color: var(--ink); font: inherit; font-size: 12.5px; }
.wb-upload .form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.wb-upload .btn { min-height: 40px; margin-top: 14px; border-radius: 10px; font-size: 13px; }
.wb-footer { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px; margin-top: 8px; padding-top: 22px; border-top: 1px solid var(--line); color: var(--muted); font-size: 11.5px; }
@media (max-width: 1050px) {
  .wb-grid, .wb-two { grid-template-columns: 1fr; }
  .wb-side { display: grid; grid-template-columns: 1fr 1fr; }
}
@media (max-width: 620px) {
  .wb-head { align-items: flex-start; flex-direction: column; gap: 10px; }
  .wb-head h1 { font-size: 28px; }
  .wb-card { padding: 16px; border-radius: 14px; }
  .wb-side { grid-template-columns: 1fr; }
  .wb-timer { font-size: 38px; }
  .wb-recent .tracks { grid-template-columns: 1fr; }
  .wb-upload .form-grid { grid-template-columns: 1fr; }
}
"""

PAGE_CSS += RAIL_CSS

INDEX_BODY = """
<div class="app">
  <aside class="rail">
    <a class="brand" href="/" aria-label="回到工作台">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path d="M4 12h2.5l1.8-5 3.2 10 2.2-7 1.8 4H20"/>
        </svg>
      </span>
      <span>面试复盘<small>本地录音 · 复盘</small></span>
    </a>
    <nav class="nav" aria-label="页面导航">
      <a class="active" href="/"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v18M5 10v4M19 10v4M8 7v10M16 7v10"/></svg>工作台</a>
      <a href="/sessions"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="5" width="16" height="14" rx="2"/><path d="M8 9h8M8 13h5"/></svg>面试库</a>
      <a href="/docs"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h9l3 3v15H6z"/><path d="M9 11h6M9 15h6"/></svg>报告</a>
      <a href="/recordings"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V7a3 3 0 0 0-3-3Z"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>原始录音</a>
      <a href="/cross"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 18V9M10 18V5M16 18v-7M22 18H2"/></svg>跨场分析</a>
    </nav>
    <div class="rail-foot">录音、转写和报告只保存在这台电脑。<br>请仅在你已获得同意的场景下录音。</div>
  </aside>

  <main class="main">
    <header class="wb-head">
      <div>
        <div class="wb-eyebrow">Recording</div>
        <h1>工作台</h1>
        <p class="wb-sub">面试前先自检，再录一场。录音和转写只保存在这台电脑。</p>
      </div>
      <a class="wb-head-link" href="/sessions">打开面试库 →</a>
    </header>

    <section class="wb-grid">
      <div class="wb-card wb-record">
        <div class="wb-card-head">
          <div>
            <h2>本次录音</h2>
            <p class="wb-muted">开始后保持这个窗口打开；结束点“停止录音”。</p>
          </div>
          <span class="wb-pill" id="status-badge">读取状态中</span>
        </div>
        <div class="wb-timer-row">
          <div class="wb-timer" id="elapsed">00:00</div>
          <div class="wb-timer-meta">
            <strong>录音时长</strong>
            <span id="state-note">正在连接本地服务</span>
          </div>
        </div>

        <div class="wb-actions">
          <button class="btn primary" id="btn-start" type="button">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5" fill="currentColor" stroke="none"/></svg>
            <span class="btn-label">开始录音</span>
          </button>
          <button class="btn danger" id="btn-stop" type="button" disabled>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>
            <span class="btn-label">停止录音</span>
          </button>
        </div>

        <label class="wb-consent">
          <input type="checkbox" id="consent">
          <span>我已告知面试官，并确认当地法律允许录音</span>
        </label>
        <p class="wb-error" id="msg" role="status" aria-live="polite"></p>

        <div class="wb-divider"></div>
        <div class="wb-probe-row">
          <button class="btn ghost" id="btn-probe" type="button">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 12h3l2-5 3 10 2-6 2 3h4"/></svg>
            设备自检（10 秒）
          </button>
          <span class="wb-probe-result" id="probe">还没有自检</span>
        </div>
      </div>

      <aside class="wb-side">
        <section class="wb-card wb-side-card">
          <h2>录音前检查</h2>
          <ol class="wb-steps">
            <li><span>1</span><p>让会议播放声音，点一次 <b>设备自检</b>。</p></li>
            <li><span>2</span><p>确认“对方”和“我”都有电平，再点 <b>开始录音</b>。</p></li>
            <li><span>3</span><p>结束后停止录音；要分析，到 <a href="/sessions">面试库</a> 打开这场。</p></li>
          </ol>
        </section>
        <section class="wb-card wb-side-card">
          <h2>输出位置</h2>
          <code class="wb-out" id="out">—</code>
          <p class="wb-muted">录音只保存在本机 <code>data/raw/</code>，不会自动上传。</p>
        </section>
      </aside>
    </section>

    <section class="wb-card wb-recent" id="recent">
      <div class="wb-section-head">
        <h2>最近录音</h2>
        <span class="wb-muted">展开试听；分析在面试库的详情里</span>
      </div>
      <div class="recent-list" id="recent-list">
        <div class="empty">加载中…</div>
      </div>
    </section>

    <div class="wb-two" id="sessions">
      <section class="wb-card wb-sessions">
        <div class="wb-section-head"><h2>最近面试</h2><a href="/sessions" class="wb-small-link">查看全部 →</a></div>
        <table class="table wb-table">
          <thead><tr><th>会话</th><th>状态</th></tr></thead>
          <tbody><!--SESSIONS--></tbody>
        </table>
      </section>

      <section class="wb-card wb-upload">
        <div class="wb-section-head"><h2>手机文件上传</h2><span class="wb-pill muted">可选</span></div>
        <p class="wb-muted">手机和电脑同一 Wi-Fi 时，在手机浏览器打开本机局域网地址；上传后自动转写分析。</p>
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

    <footer class="wb-footer">
      <span>录音前请确认知情同意；录音只留在本机。</span>
      <span>本地服务 · <code>127.0.0.1:8765</code></span>
    </footer>
  </main>
</div>
<div class="toast" id="toast" role="status" aria-live="polite"></div>

<script>
(function () {
  if (typeof window.__homeCleanup === "function") {
    try { window.__homeCleanup(); } catch (e) {}
    window.__homeCleanup = null;
  }
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
  const fmt = (sec) => {
    sec = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return (h ? String(h).padStart(2, "0") + ":" : "") + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
  };
  const when = (row) => {
    const m = String(row.started_at || "").match(/^(\\d{4})-(\\d{2})-(\\d{2})T(\\d{2}):(\\d{2})/);
    return m ? m[1] + "-" + m[2] + "-" + m[3] + " " + m[4] + ":" + m[5] : (row.name || "");
  };
  const labels = {probe: "自检中", recording: "录音中", stopping: "正在停止"};
  const state = {pending: "", recentSig: "", justStopped: false, toastTimer: 0, lastRecord: ""};

  function toast(message) {
    const el = $("toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => el.classList.remove("show"), 3600);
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

  function setLabel(id, text) {
    const el = $(id).querySelector(".btn-label");
    if (el) el.textContent = text;
  }

  function paintPending() {
    const starting = state.pending === "start";
    const stopping = state.pending === "stop";
    $("btn-start").disabled = !!state.pending;
    $("btn-stop").disabled = !starting;
    $("btn-probe").disabled = !!state.pending;
    setLabel("btn-start", starting ? "正在开始…" : "开始录音");
    setLabel("btn-stop", stopping ? "正在停止…" : "停止录音");
  }

  async function act(kind, fn) {
    if (state.pending) return;
    state.pending = kind;
    $("msg").textContent = "";
    paintPending();
    try {
      await fn();
      if (kind === "stop") state.justStopped = true;
    } catch (e) {
      $("msg").textContent = e.message || String(e);
      toast(e.message || String(e));
    } finally {
      state.pending = "";
      await refresh();
    }
  }

  function trackEl(track) {
    const box = document.createElement("div");
    box.className = "track";
    const head = document.createElement("div");
    head.className = "track-head";
    head.innerHTML = '<span class="track-label">' + esc(track.label || track.kind) + '</span>' +
      '<span class="track-note">' + (track.files || []).length + ' 段</span>';
    box.appendChild(head);
    const files = track.files || [];
    if (!files.length) return box;
    const audio = new Audio();
    audio.preload = "metadata";
    let index = 0;

    const player = document.createElement("div");
    player.className = "player";
    const play = document.createElement("button");
    play.type = "button";
    play.className = "pbtn";
    const cur = document.createElement("span");
    cur.className = "ptime";
    cur.textContent = "0:00";
    const range = document.createElement("input");
    range.type = "range";
    range.className = "prange";
    range.min = "0";
    range.max = "0";
    range.step = "0.1";
    range.value = "0";
    range.setAttribute("aria-label", (track.label || track.kind) + "录音进度");
    const total = document.createElement("span");
    total.className = "ptime";
    total.textContent = "0:00";

    const playSvg = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5.5v13l11-6.5z"/></svg>';
    const pauseSvg = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="7" y="5.5" width="3.5" height="13" rx="1"/><rect x="13.5" y="5.5" width="3.5" height="13" rx="1"/></svg>';

    function paint() {
      const max = Number(range.max) || 0;
      const value = Number(range.value) || 0;
      range.style.setProperty("--p", (max > 0 ? Math.min(100, value / max * 100) : 0) + "%");
    }
    function setIcon() {
      play.innerHTML = audio.paused ? playSvg : pauseSvg;
      play.setAttribute("aria-label", audio.paused ? "播放" : "暂停");
    }
    function load() {
      audio.src = files[index].url;
      range.max = "0";
      range.value = "0";
      cur.textContent = "0:00";
      total.textContent = "0:00";
      paint();
      setIcon();
    }
    function sync() {
      note.textContent = files.length > 1 ? "第 " + (index + 1) + " / " + files.length + " 段" : "";
      download.href = files[index].url;
      download.download = files[index].name;
    }

    play.addEventListener("click", () => {
      if (audio.paused) audio.play().catch(() => {});
      else audio.pause();
    });
    audio.addEventListener("play", setIcon);
    audio.addEventListener("pause", setIcon);
    audio.addEventListener("loadedmetadata", () => {
      if (Number.isFinite(audio.duration)) {
        range.max = String(audio.duration);
        total.textContent = fmt(audio.duration);
      }
      paint();
    });
    audio.addEventListener("timeupdate", () => {
      range.value = String(audio.currentTime || 0);
      cur.textContent = fmt(audio.currentTime);
      paint();
    });
    range.addEventListener("input", () => {
      audio.currentTime = Number(range.value) || 0;
      cur.textContent = fmt(audio.currentTime);
      paint();
    });
    audio.addEventListener("ended", () => {
      if (index + 1 < files.length) {
        index += 1;
        load();
        sync();
        audio.play().catch(() => {});
      } else {
        setIcon();
      }
    });

    const foot = document.createElement("div");
    foot.className = "track-foot";
    const note = document.createElement("span");
    const download = document.createElement("a");
    download.textContent = "下载本段";

    player.appendChild(play);
    player.appendChild(cur);
    player.appendChild(range);
    player.appendChild(total);
    box.appendChild(player);
    sync();
    load();
    foot.appendChild(note);
    foot.appendChild(download);
    box.appendChild(foot);
    return box;
  }

  function renderRecent(rows, record) {
    const latest = record && record.name ? record.name : "";
    const sig = JSON.stringify({rows: rows || [], latest: latest});
    if (sig === state.recentSig) return;
    state.recentSig = sig;
    const root = $("recent-list");
    root.innerHTML = "";
    if (!rows || !rows.length) {
      root.innerHTML = '<div class="empty">还没有录音。点上面的“开始录音”，录完第一条会出现在这里。</div>';
      return;
    }
    rows.forEach((row, idx) => {
      const isLatest = idx === 0;
      const details = document.createElement("details");
      details.className = "recording" + (isLatest ? " newest" : "");
      details.open = isLatest;
      details.dataset.name = row.name;
      const summary = document.createElement("summary");
      summary.innerHTML = '<div class="rec-main"><div class="rec-title">' +
        esc(when(row)) +
        (isLatest ? ' <span class="pill done">最新</span>' : '') +
        '</div><div class="rec-sub">' + esc(row.name) +
        ' · 对方 ' + (row.system_files || 0) + ' 段 · 我 ' + (row.mic_files || 0) + ' 段</div>' +
        (row.warning ? '<div class="rec-warn">' + esc(row.warning) + '</div>' : '') +
        '</div><div class="rec-side"><span class="rec-duration">' + fmt(row.duration_sec) +
        '</span><span class="chevron" aria-hidden="true">⌄</span></div>';
      details.appendChild(summary);

      const body = document.createElement("div");
      body.className = "rec-body";
      const tracks = document.createElement("div");
      tracks.className = "tracks";
      (row.tracks || []).forEach((t) => tracks.appendChild(trackEl(t)));
      body.appendChild(tracks);

      const actions = document.createElement("div");
      actions.className = "rec-actions";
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
          result.textContent = v.passed ? "通过：两轨都有声音" : ("失败：" + (v.reasons || []).join("；"));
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
    if (!p) {
      root.innerHTML = "还没有自检";
      return;
    }
    const sys = p.system || {}, mic = p.mic || {};
    const db = (v) => v == null ? "—" : Number(v).toFixed(1) + " dBFS";
    root.innerHTML = '<span class="' + (p.passed ? "probe-ok" : "probe-bad") + '">' +
      (p.passed ? "自检通过" : "自检未通过") + '</span> · 对方 ' + db(sys.rms_dbfs) +
      ' · 我 ' + db(mic.rms_dbfs) +
      ((p.reasons || []).length ? '<br><span class="probe-bad">' + esc(p.reasons.join("；")) + '</span>' : '');
  }

  function update(s) {
    const job = s.job || "";
    const isRecording = job === "recording";
    const busy = !!job || !!state.pending;
    $("status-badge").className = "wb-pill " + (isRecording ? "rec" : job ? "busy" : (s.record ? "done" : ""));
    $("status-badge").textContent = state.pending === "start" ? "正在开始" :
      state.pending === "stop" ? "正在停止" : (labels[job] || (s.record ? "已保存" : "空闲"));
    $("state-note").textContent = isRecording ? "正在录制，面试结束再点停止" :
      job === "probe" ? "正在检测设备电平" : (s.error ? s.error : "准备就绪");
    const seconds = isRecording || job === "probe" ? s.elapsed : (s.record ? s.record.duration_sec : 0);
    $("elapsed").textContent = fmt(seconds);
    $("out").textContent = s.out || (s.record && s.record.out) || "—";
    $("msg").textContent = s.error || "";
    const pendingStart = state.pending === "start";
    const pendingStop = state.pending === "stop";
    $("btn-start").disabled = busy || isRecording;
    $("btn-stop").disabled = !(isRecording || pendingStart || pendingStop);
    $("btn-probe").disabled = busy;
    setLabel("btn-start", pendingStart ? "正在开始…" : "开始录音");
    setLabel("btn-stop", pendingStop ? "正在停止…" : "停止录音");
    renderProbe(s.probe);
    renderRecent(s.recent, s.record);
    if (s.record && s.record.name !== state.lastRecord) {
      state.lastRecord = s.record.name;
      if (state.justStopped) {
        state.justStopped = false;
        toast("录音已保存，已展开最新一条");
        const first = document.querySelector("#recent-list .recording");
        if (first) first.scrollIntoView({behavior: "smooth", block: "nearest"});
      }
    }
  }

  async function refresh() {
    let s;
    try {
      s = await (await fetch("/api/status")).json();
    } catch (e) {
      $("state-note").textContent = "无法连接本地服务，请确认 start.cmd 窗口还在";
      return;
    }
    update(s);
  }

  $("btn-probe").addEventListener("click", () => act("probe", () => post("/api/probe", {seconds: "10"})));
  $("btn-start").addEventListener("click", () => {
    if (!$("consent").checked) {
      $("msg").textContent = "请先勾选知情同意，再开始录音。";
      $("consent").focus();
      return;
    }
    act("start", () => post("/api/record/start", {consent: "1"}));
  });
  $("btn-stop").addEventListener("click", () => act("stop", () => post("/api/record/stop")));

  refresh();
  const refreshTimer = setInterval(refresh, 1500);
  window.__homeCleanup = () => clearInterval(refreshTimer);
})();
</script>
"""
