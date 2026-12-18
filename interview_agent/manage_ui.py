"""面试库、报告与文档编辑页面。"""
from __future__ import annotations

import html
import difflib
import json
import urllib.parse
from pathlib import Path

from .ui_theme import RAIL_CSS, SPA_JS

MANAGE_CSS = r"""
:root{--bg:#f3f0e8;--surface:#fffdf8;--surface-2:#faf7ef;--ink:#1b211e;--muted:#67746e;--line:#e3ddd1;--accent:#0d6b5f;--accent-strong:#084f46;--accent-soft:#e6f2ee;--gold:#b8873f;--danger:#b42318;--warn:#9a5b0a;--radius:16px;--shadow:0 10px 30px rgba(35,40,34,.06)}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 "Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
button,input,textarea,select{font:inherit}
.app{display:grid;grid-template-columns:232px minmax(0,1fr);min-height:100vh}
.rail{position:sticky;top:0;align-self:start;height:100vh;padding:26px 18px 20px;background:#17211d;color:#eef3ef;display:flex;flex-direction:column;gap:28px}
.brand{display:flex;gap:11px;align-items:center;color:#fff;font-weight:700;letter-spacing:.02em}
.brand:hover{text-decoration:none}
.brand-mark{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:var(--accent);color:#fff}
.brand-mark svg{width:19px;height:19px}
.brand small{display:block;color:#aebdb6;font-size:11px;font-weight:400;letter-spacing:0}
.nav{display:flex;flex-direction:column;gap:4px}
.nav a{display:flex;align-items:center;gap:9px;padding:10px 12px;border-radius:10px;color:#c9d6d0;font-size:14px}
.nav a:hover{background:rgba(255,255,255,.07);color:#fff;text-decoration:none}
.nav a.active{background:rgba(13,107,95,.35);color:#fff;font-weight:600}
.nav svg{width:17px;height:17px;opacity:.8}
.rail-foot{margin-top:auto;color:#91a39b;font-size:12px;line-height:1.6;border-top:1px solid rgba(255,255,255,.1);padding-top:14px}
.main{min-width:0;padding:30px 38px 64px}
.page-head{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;margin-bottom:24px}
.eyebrow{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--gold);font-weight:700;margin-bottom:5px}
h1{font-family:Georgia,"Songti SC","SimSun",serif;font-weight:600;font-size:30px;line-height:1.25;margin:0 0 6px;letter-spacing:-.01em}
h2{font-size:15px;margin:0 0 12px;letter-spacing:.01em}
.sub{color:var(--muted);font-size:13px}
.muted{color:var(--muted);font-size:12.5px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow)}
.pad{padding:20px 22px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:40px;padding:0 14px;border-radius:10px;border:1px solid var(--line);background:var(--surface);color:var(--ink);font-size:13px;font-weight:600;cursor:pointer;transition:background .15s,border-color .15s,transform .1s}
.btn:hover{border-color:#c8bfae;text-decoration:none;background:var(--surface-2)}
.btn:active{transform:translateY(1px)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}.btn.primary:hover{background:var(--accent-strong)}
.btn.danger{color:var(--danger);border-color:#efcfc9;background:#fff8f6}.btn.danger:hover{background:#fdece8}
.btn.small{min-height:32px;padding:0 10px;font-size:12px;border-radius:8px}
.btn.ghost{background:transparent}
.btn:focus-visible,.nav a:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible{outline:3px solid rgba(13,107,95,.35);outline-offset:2px}
.pill{display:inline-flex;align-items:center;gap:5px;border-radius:99px;padding:3px 9px;font-size:11.5px;background:#eef2ef;color:#4a5a53;white-space:nowrap}
.pill::before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor;opacity:.7}
.pill.done{background:#e7f4ef;color:#0b6b5a}.pill.transcribed,.pill.confirmed{background:#fbf1df;color:#8a5a13}.pill.failed{background:#fdece8;color:#a8291d}
.pill.recorded{background:#e8f1f5;color:#256079}
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:18px}
.search{flex:1;min-width:210px;max-width:360px;min-height:40px;border:1px solid var(--line);background:var(--surface);border-radius:10px;padding:0 12px;color:var(--ink)}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:20px}
.stat{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:15px 17px}.stat b{display:block;font:600 28px/1.1 Georgia,serif;color:var(--ink)}.stat span{font-size:12px;color:var(--muted)}
.session-list{display:grid;gap:12px}
.session-card{display:grid;grid-template-columns:1fr auto;gap:18px;padding:19px 22px;align-items:center}
.session-card h3{font-size:18px;margin:0 0 4px;font-family:Georgia,"Songti SC",serif;font-weight:600}
.session-meta{display:flex;gap:8px 14px;flex-wrap:wrap;color:var(--muted);font-size:12.5px;margin-top:8px}
.session-side{display:flex;flex-direction:column;align-items:flex-end;gap:10px}
.empty{padding:34px 20px;text-align:center;color:var(--muted);background:var(--surface);border:1px dashed #d8d0c0;border-radius:var(--radius)}
.grid{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(280px,.8fr);gap:18px;align-items:start}
.audio-group+.audio-group{margin-top:14px;border-top:1px solid #eee7da;padding-top:14px}
.audio-row{display:grid;grid-template-columns:52px 1fr 58px;gap:10px;align-items:center;padding:8px 0}
.audio-row audio{width:100%;height:34px}
.audio-row .dur{color:var(--muted);font-size:11.5px;text-align:right;font-variant-numeric:tabular-nums}
.audio-tag{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--accent);background:var(--accent-soft);border-radius:6px;padding:3px 6px;text-align:center}
.meta{display:grid;grid-template-columns:78px 1fr;gap:9px 12px;margin:0 0 14px;font-size:13px}.meta dt{color:var(--muted)}.meta dd{margin:0;overflow-wrap:anywhere}
.field{display:grid;gap:5px;margin-top:10px}.field label{font-size:12px;color:var(--muted)}
.field input,.field textarea,.field select{width:100%;border:1px solid var(--line);border-radius:9px;padding:8px 10px;background:#fff;color:var(--ink)}
.field textarea{min-height:70px;resize:vertical}
.form-actions{display:flex;gap:8px;justify-content:flex-end;margin-top:12px;flex-wrap:wrap}
.notice{border:1px solid #e7cfa3;background:#fff8ea;color:#75521d;border-radius:12px;padding:11px 14px;margin-bottom:14px;font-size:13px}
.notice.ok{border-color:#bfddd3;background:#eef8f4;color:#1d5f50}
.report-list{display:grid;gap:13px}
.report-card{padding:19px 21px}
.report-card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;margin-bottom:12px}
.report-card-title{font-family:Georgia,"Songti SC",serif;font-size:18px;font-weight:600}
.report-card-sub{color:var(--muted);font-size:12.5px;margin-top:3px}
.report-links{display:flex;gap:7px;flex-wrap:wrap}
.report-links a{border:1px solid var(--line);border-radius:8px;padding:6px 10px;background:#fff;font-size:12.5px;color:#354a41}
.report-links a:hover{border-color:var(--accent);color:var(--accent);text-decoration:none}
.doc-layout{display:grid;grid-template-columns:210px minmax(0,1fr);gap:22px;align-items:start}
.doc-side{position:sticky;top:22px;display:flex;flex-direction:column;gap:3px;background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:9px}
.doc-side a{padding:9px 10px;border-radius:8px;font-size:13px;color:#4d5d55}.doc-side a:hover{background:var(--surface-2);text-decoration:none}.doc-side a.active{background:var(--accent-soft);color:var(--accent);font-weight:700}
.doc-main{min-width:0}
.doc-toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.doc-toolbar .spacer{flex:1}
.md{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:30px 36px;font-size:15px;line-height:1.8;color:#26322c;max-width:none}
.md h1{font-size:29px;margin:0 0 20px}.md h2{font-size:21px;margin:30px 0 11px;padding-bottom:7px;border-bottom:1px solid #eee7da;font-family:Georgia,"Songti SC",serif}.md h3{font-size:17px;margin:24px 0 8px}
.md p{margin:11px 0}.md ul,.md ol{margin:10px 0;padding-left:24px}.md li{margin:5px 0}.md strong{color:#151c18}
.md blockquote{margin:16px 0;padding:12px 16px;border-left:3px solid var(--accent);background:#f1f8f5;border-radius:0 10px 10px 0;color:#40534b}
.md table{width:100%;border-collapse:collapse;margin:16px 0;font-size:13.5px;display:block;overflow-x:auto}
.md th,.md td{border:1px solid #e5dece;padding:9px 11px;text-align:left;vertical-align:top}.md th{background:#f7f3e9;font-weight:600;white-space:nowrap}.md tr:nth-child(even) td{background:#fcfaf4}
.md code{background:#f0ede4;border-radius:4px;padding:2px 5px;font-family:ui-monospace,Consolas,monospace;font-size:.92em}
.md pre{background:#17211d;color:#e7eee9;padding:14px 16px;border-radius:10px;overflow-x:auto}.md pre code{background:transparent;color:inherit;padding:0}
.md hr{border:0;border-top:1px solid #ebe4d6;margin:24px 0}.md a{color:var(--accent);text-decoration:underline}
.editor{display:flex;flex-direction:column;gap:9px}
.seg{display:grid;grid-template-columns:92px 112px minmax(0,1fr);gap:10px;align-items:start;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.seg .ts{font:12px ui-monospace,Consolas,monospace;color:var(--muted);padding-top:9px}
.seg select{min-height:36px;border:1px solid var(--line);border-radius:8px;padding:0 6px;background:#fff;font-size:12px}
.seg textarea{width:100%;min-height:46px;border:1px solid var(--line);border-radius:8px;padding:8px 10px;resize:vertical;background:#fff;line-height:1.65}
.savebar{position:sticky;top:0;z-index:4;display:flex;align-items:center;gap:10px;flex-wrap:wrap;background:rgba(243,240,232,.94);backdrop-filter:blur(8px);border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin-bottom:14px}
.savebar .spacer{flex:1}
.change-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px}
.change-label{font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:5px}
.change-text{font-size:14px;line-height:1.8;overflow-wrap:anywhere}
.change-text.del del{background:#fde8e4;color:#8f1d12;text-decoration:line-through;border-radius:3px;padding:1px 2px}
.change-text.ins ins{background:#dff3ea;color:#075546;text-decoration:none;border-radius:3px;padding:1px 2px}
.change-meta{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;color:var(--muted);font-size:12px}
.danger-box{border:1px solid #efcfc9;background:#fff8f6;border-radius:16px;padding:20px 22px}
.danger-box h2{color:#8f1d12}
.confirm-input{width:100%;min-height:42px;border:1px solid var(--line);border-radius:9px;padding:0 11px;margin:8px 0 12px;font:inherit}
.diff-stats{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 16px}
.diff-stats span{border:1px solid var(--line);background:var(--surface);border-radius:99px;padding:4px 10px;font-size:12px;color:var(--muted)}
.card-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px}
.card-head h2{margin:0}
.term-add{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 0 14px;border-bottom:1px solid var(--line)}
.term-add input{min-height:34px;border:1px solid var(--line);border-radius:8px;padding:0 9px;font:inherit;background:#fff;min-width:150px}
.voice-recorder{display:flex;flex-wrap:wrap;align-items:center;gap:12px;padding:12px 14px;margin-bottom:14px;border:1px solid var(--line);border-radius:12px;background:var(--surface-2)}
.voice-recorder .btn{min-height:40px}
.term-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 0;border-bottom:1px solid #efe9de;flex-wrap:wrap}
.term-row:last-child{border-bottom:0}
.term-filter{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.term-filter a{border:1px solid var(--line);border-radius:99px;padding:4px 10px;font-size:12px;color:var(--muted);background:var(--surface)}
.term-filter a.active{background:var(--accent);border-color:var(--accent);color:#fff}
.term-arrow{color:var(--muted);margin:0 6px}
.term-meta{color:var(--muted);font-size:12px;margin-top:3px}
.term-actions{display:flex;gap:5px;flex-wrap:wrap}
.term-actions form{margin:0}
@media(max-width:960px){.app{grid-template-columns:1fr}.rail{position:sticky;top:0;z-index:20;height:auto;padding:10px 14px;flex-direction:row;align-items:center;gap:10px;overflow-x:auto}.rail .brand{flex:0 0 auto}.rail .brand small,.rail-foot{display:none}.nav{flex-direction:row;gap:2px;flex-wrap:nowrap}.nav a{white-space:nowrap;padding:8px 10px;font-size:13px}.main{padding:22px 16px 50px}.grid,.doc-layout{grid-template-columns:1fr}.doc-side{position:static;flex-direction:row;flex-wrap:wrap}.stats{grid-template-columns:repeat(2,1fr)}.session-card{grid-template-columns:1fr}.session-side{align-items:flex-start}.md{padding:20px 17px}.page-head{align-items:flex-start;flex-direction:column}.seg{grid-template-columns:1fr;gap:6px}.seg .ts{padding-top:0}.audio-row{grid-template-columns:42px 1fr 48px}.change-row{grid-template-columns:1fr}}
"""
MANAGE_CSS += RAIL_CSS


def _e(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


def _doc_label(name: str) -> str:
    labels = {
        "01_原始转录.md": "01 原始转录",
        "02_归一化转录.md": "02 问答实录",
        "03_问题与回答质量.md": "03 问答质量",
        "04_提升清单.md": "04 提升清单",
        "05_表达与状态分析.md": "05 表达与状态",
        "06_综合复盘.md": "06 综合复盘",
    }
    return labels.get(name, name)


def _doc_url(sid: str, name: str) -> str:
    return f"/session/{urllib.parse.quote(sid)}/doc/{urllib.parse.quote(name)}"


def _shell(title: str, body: str, active: str = "sessions") -> str:
    items = [
        ("record", "/", "工作台", '<path d="M12 3v18M5 10v4M19 10v4M8 7v10M16 7v10"/>'),
        ("sessions", "/sessions", "面试库", '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M8 9h8M8 13h5"/>'),
        ("docs", "/docs", "报告", '<path d="M6 3h9l3 3v15H6z"/><path d="M9 11h6M9 15h6"/>'),
        ("recordings", "/recordings", "原始录音", '<path d="M12 4a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V7a3 3 0 0 0-3-3Z"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>'),
        ("cross", "/cross", "跨场分析", '<path d="M4 18V9M10 18V5M16 18v-7M22 18H2"/>'),
        ("memory", "/memory", "记忆与术语", '<path d="M12 4a4 4 0 0 0-4 4v1a4 4 0 0 0 0 7 3 3 0 0 0 4 3V4Z"/><path d="M12 4a4 4 0 0 1 4 4v1a4 4 0 0 1 0 7 3 3 0 0 1-4 3"/>'),
    ]
    nav = "".join(
        f'<a class="{"active" if key == active else ""}" href="{href}">'
        f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{icon}</svg>{label}</a>'
        for key, href, label, icon in items
    )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title)} · 面试复盘</title><style>{MANAGE_CSS}</style></head>
<body><div class="app">
<aside class="rail">
  <a class="brand" href="/"><span class="brand-mark"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 12h2.5l1.8-5 3.2 10 2.2-7 1.8 4H20"/></svg></span><span>面试复盘<small>本地录音 · 复盘</small></span></a>
  <nav class="nav">{nav}</nav>
  <div class="rail-foot">录音、转写和报告只保存在这台电脑。<br>请仅在你已获得同意的场景下录音。</div>
</aside>
<main class="main">{body}</main>
</div><script id="spa-nav" data-spa="1">{SPA_JS}</script></body></html>"""


def _status_label(status: str) -> str:
    labels = {
        "recorded": "已入库",
        "transcribing": "转写中",
        "normalizing": "整理中",
        "transcribed": "待确认转写",
        "confirmed": "已确认转写",
        "analyzing": "分析中",
        "reporting": "生成中",
        "correcting": "AI 校正中",
        "done": "已完成",
        "failed": "失败",
    }
    cls = status if status in {"recorded", "transcribing", "transcribed", "confirmed", "done", "failed"} else ""
    return f'<span class="pill {cls}">{_e(labels.get(status, status or "未知"))}</span>'


def _doc_actions(sid: str, name: str, *, compact: bool = False) -> str:
    sid = urllib.parse.quote(sid)
    if name in {"01_原始转录.md", "02_归一化转录.md"}:
        edit = f'<a class="btn small ghost" href="/session/{sid}/edit/{urllib.parse.quote(name)}">编辑文本</a>'
    else:
        edit = ""
    delete = ""
    if name not in {"01_原始转录.md", "02_归一化转录.md"}:
        delete = (
            f'<form method="post" action="/session/{sid}/doc/{urllib.parse.quote(name)}/delete" style="display:inline;margin:0" '
            f'onsubmit="return confirm(\'删除这份报告？会移到 archive/trash，仍可手动恢复。\')">'
            f'<button class="btn small danger" type="submit">删除</button></form>'
        )
    return f'<a class="btn small ghost" href="{_doc_url(sid, name)}">查看</a>{edit}{delete}'


def _message(message: str) -> str:
    return f'<div class="notice ok">{_e(message)}</div>' if message else ""


def _stats_html(stats: dict | None) -> str:
    if not isinstance(stats, dict) or not stats:
        return ""
    bits = []
    if stats.get("api_batches") is not None:
        bits.append(f"API 批次 {int(stats.get('api_batches') or 0)}")
    if stats.get("cache_hits") is not None:
        bits.append(f"缓存命中 {int(stats.get('cache_hits') or 0)}")
    total = int(stats.get("total_tokens") or 0)
    if total:
        bits.append(
            f"tokens {int(stats.get('prompt_tokens') or 0)} / {int(stats.get('completion_tokens') or 0)} / {total}"
        )
    if not bits:
        return ""
    return "".join(f"<span>{_e(bit)}</span>" for bit in bits)


def sessions_page(rows: list, doc_counts: dict[str, int] | None = None, message: str = "") -> str:
    doc_counts = doc_counts or {}
    total = len(rows)
    done = sum(1 for r in rows if r["status"] == "done")
    pending = sum(1 for r in rows if r["status"] in {"transcribed", "confirmed"})
    cards = []
    for row in rows:
        iid = row["id"]
        review = str(row["self_review"] or "").strip()
        cards.append(
            f"""<article class="card session-card" data-search="{_e((row['company'] or '') + ' ' + (row['role'] or '') + ' ' + (row['round'] or ''))}">
  <div><h3><a href="/interviews/{urllib.parse.quote(iid)}">{_e(row['company'] or '未填写公司')}</a></h3>
  <div class="sub">{_e(row['role'] or '未填写岗位')} · {_e(row['round'] or '未填写轮次')}</div>
  <div class="session-meta"><span>{_e((row['created_at'] or '')[:16].replace('T', ' '))}</span><span>{int(row['recording_count'] or 0)} 段录音</span><span>{int(doc_counts.get(iid, 0))} 份文档</span>{('<span>自评：' + _e(review[:60]) + ('…' if len(review) > 60 else '') + '</span>') if review else ''}</div></div>
  <div class="session-side">{_status_label(row['status'])}<a class="btn small" href="/interviews/{urllib.parse.quote(iid)}">打开场次</a></div>
</article>"""
        )
    content = f'<div class="session-list" id="session-list">{"".join(cards)}</div>' if cards else '<div class="empty">还没有面试。先录一场，或把已有的手机录音导入。</div>'
    body = f"""<div class="page-head"><div><div class="eyebrow">Interviews</div><h1>面试库</h1><div class="sub">一场面试一条记录；录音、转写、问答和 AI 报告都挂在同一场里。</div></div><a class="btn primary" href="/">录一场</a></div>
{_message(message)}
<div class="stats"><div class="stat"><b>{total}</b><span>面试场次</span></div><div class="stat"><b>{done}</b><span>已完成复盘</span></div><div class="stat"><b>{pending}</b><span>待确认文本</span></div><div class="stat"><b>{sum(doc_counts.values())}</b><span>报告文档</span></div></div>
<div class="toolbar"><input class="search" id="search" type="search" placeholder="搜索公司 / 岗位 / 轮次" aria-label="搜索面试"><span class="muted">按时间倒序</span></div>
{content}
<script>document.getElementById('search')?.addEventListener('input',function(){{const q=this.value.trim().toLowerCase();document.querySelectorAll('#session-list .session-card').forEach(function(c){{c.style.display=(c.dataset.search||'').toLowerCase().includes(q)?'':'none';}});}});</script>"""
    return _shell("面试库", body, "sessions")


def _audio_section(recordings: list) -> str:
    groups: dict[str, list] = {"full": [], "system": [], "mic": []}
    for r in recordings:
        groups.setdefault(r["kind"], []).append(r)
    blocks = []
    for kind, label in (("full", "整场录音"), ("system", "对方轨"), ("mic", "我的轨")):
        items = groups.get(kind, [])
        if not items:
            continue
        rows = []
        for r in items:
            path = Path(r["path"])
            url = "/media/raw/" + urllib.parse.quote(path.name)
            tag = path.name.split(".")[-2] if "." in path.name else ""
            rows.append(
                f'<div class="audio-row"><span class="audio-tag">{_e(tag)}</span>'
                f'<div><audio controls preload="none" src="{url}"></audio><div class="muted">{_e(path.name)}</div></div>'
                f'<span class="dur">{float(r["duration_sec"] or 0):.1f}s</span></div>'
            )
        blocks.append(f'<div class="audio-group"><h2>{_e(label)}</h2>{"".join(rows)}</div>')
    return "".join(blocks) or '<div class="empty" style="border:0">没有登记音频</div>'


def _docs_list(docs: list) -> str:
    if not docs:
        return '<div class="empty" style="border:0;padding:18px 0">还没有文档。先转写这场面试。</div>'
    rows = []
    for item in docs:
        sid, name = item[0], item[1]
        rows.append(
            f'<div class="doc-row" style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 0;border-bottom:1px solid #eee7da">'
            f'<div><a href="{_doc_url(sid, name)}"><strong>{_e(_doc_label(name))}</strong></a><div class="muted">{_e(name)}</div></div>'
            f'<div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end">{_doc_actions(sid, name)}</div></div>'
        )
    return "".join(rows)


def interview_page(row, recordings: list, docs: list, message: str = "", stale: bool = False) -> str:
    iid = _e(row["id"])
    busy = row["status"] in {"transcribing", "normalizing", "analyzing", "reporting"}
    review = row["status"] == "transcribed"
    analyze_label = "处理中…" if busy else ("请先确认转写稿" if review else "转写并分析")
    analyze_disabled = " disabled" if (busy or review) else ""
    stale_notice = '<div class="notice">当前 01/02 已修改，03–06 报告可能基于旧文本，请重新生成 AI 报告。</div>' if stale else ""
    auto_refresh = "<script>setTimeout(() => location.reload(), 5000);</script>" if busy else ""
    action_html = (
        f'<form method="post" action="/interviews/{iid}/regenerate" style="margin:0"><button class="btn primary" type="submit">重新生成 AI 报告</button></form>'
        if not busy and row["status"] != "transcribed"
        else ""
    )
    body = f"""<div class="page-head"><div><div class="eyebrow">Interview</div><h1>{_e(row["company"] or "未填写公司")}</h1><div class="sub">{_e(row["role"] or "未填写岗位")} · {_e(row["round"] or "未填写轮次")} · {iid}</div></div><div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn" href="/sessions">返回面试库</a>{action_html}</div></div>
{_message(message)}{stale_notice}
<div class="grid">
  <div class="card pad"><div style="display:flex;justify-content:space-between;gap:10px;align-items:center;margin-bottom:12px"><h2 style="margin:0">录音</h2><span class="muted">{_status_label(row['status'])}</span></div>{_audio_section(recordings)}
  <details style="margin-top:16px"><summary class="muted" style="cursor:pointer">为什么对方轨里会有杂音</summary><p class="muted" style="margin:8px 0 0">对方轨录的是电脑“所有系统声音”（会议、网页、通知、其他 App 都会进来）。要更干净，请在录音时静音其他 App、关闭通知，并让会议输出与回环设备一致。</p></details></div>
  <div>
    <div class="card pad"><h2>基本信息</h2><dl class="meta"><dt>状态</dt><dd>{_status_label(row['status'])}</dd><dt>同意录音</dt><dd>{'是' if row['consent'] else '否'}</dd><dt>时长</dt><dd>{float(row['duration_sec'] or 0) / 60:.1f} 分钟</dd><dt>原始目录</dt><dd>{_e(row['source_dir'])}</dd></dl>
    <form method="post" action="/interviews/{iid}/edit"><div class="field"><label>公司</label><input name="company" value="{_e(row['company'])}" placeholder="公司"></div><div class="field"><label>岗位</label><input name="role" value="{_e(row['role'])}" placeholder="岗位"></div><div class="field"><label>轮次</label><input name="round" value="{_e(row['round'])}" placeholder="一面 / 二面"></div><div class="field"><label>自己的复盘</label><textarea name="self_review" placeholder="面试官风格、自己的表现、结果预期…">{_e(row['self_review'] or '')}</textarea></div><div class="form-actions"><button class="btn" type="submit">保存信息</button></div></form></div>
    <div class="card pad" style="margin-top:14px"><h2>下一步</h2>
      <p class="muted" style="margin-top:0">01/02 是文本源稿；03–06 是 AI 派生报告。先编辑并确认 01/02，再生成 AI 报告，能避免把未确认的转写直接交给模型。</p>
      {f'<form method="post" action="/interviews/{iid}/confirm" style="margin-bottom:9px"><button class="btn primary" type="submit">确认 01/02 文本</button></form>' if review else ''}
      <form method="post" action="/interviews/{iid}/analyze" style="margin:0"><button class="btn" type="submit"{analyze_disabled}>{analyze_label}</button></form>
      <p class="muted" style="margin:8px 0 0">“转写并分析”会重新转写；“重新生成 AI 报告”只读取当前 01/02，不重新转写。</p>
      {'<p class="muted" style="margin:8px 0 0">正在处理，页面每 5 秒自动刷新。</p>' if busy else ''}
    </div>
    <div class="card pad" style="margin-top:14px"><h2>文档</h2>{_docs_list(docs)}</div>
  </div>
</div>{auto_refresh}"""
    return _shell(row["company"] or "面试详情", body, "sessions")


def session_page(
    meta: dict, docs: list, audio: list[dict], message: str = "", changes_count: int = 0
) -> str:
    """会话详情（/session/{sid}）：录音 + 文档 + 重新生成。"""
    sid = _e(meta.get("id", ""))
    title = meta.get("company") or "未填写公司"
    stale = bool(meta.get("reports_stale"))
    stale_notice = '<div class="notice">当前 01/02 已修改，03–06 报告可能基于旧文本，请重新生成 AI 报告。</div>' if stale else ""
    confirm_html = (
        f'<form method="post" action="/session/{sid}/confirm" style="margin:0"><button class="btn primary" type="submit">确认 01/02 文本</button></form>'
        if meta.get("status") == "transcribed"
        else ""
    )
    ai_form = (
        f'<form method="post" action="/session/{sid}/correct" style="margin:0" '
        'onsubmit="return confirm(\'AI 校正会调用模型，重写 01/02，并把已有 03–06 标记为过期。继续？\')">'
        '<input type="hidden" name="force" value="1">'
        '<button class="btn" type="submit">AI 校正文本</button></form>'
    )
    changes_link = (
        f'<a class="btn small" href="/session/{sid}/changes">查看 AI 修改总览（{int(changes_count)}）</a>'
        if changes_count
        else ""
    )
    audio_html = "".join(
        f'<div class="audio-row"><span class="audio-tag">{_e(a.get("tag", ""))}</span><div><audio controls preload="none" src="{_e(a.get("url", ""))}"></audio><div class="muted">{_e(a.get("name", ""))}</div></div><span class="dur">{_e(a.get("seconds", ""))}</span></div>'
        for a in audio
    ) or '<div class="empty" style="border:0">没有音频文件</div>'
    body = f"""<div class="page-head"><div><div class="eyebrow">Session</div><h1>{_e(title)}</h1><div class="sub">{_e(meta.get('role') or '未填写岗位')} · {_e(meta.get('round') or '未填写轮次')} · {sid}</div></div><div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn" href="/docs">报告库</a><form method="post" action="/session/{sid}/regenerate" style="margin:0"><button class="btn primary" type="submit">重新生成 AI 报告</button></form></div></div>
{_message(message)}{stale_notice}
<div class="grid"><div class="card pad"><h2>录音</h2>{audio_html}<details style="margin-top:14px"><summary class="muted" style="cursor:pointer">录音说明</summary><p class="muted" style="margin:8px 0 0">音频在本地；分析只把文本发给配置的 LLM。原始文件保留在 source/ 和 audio/。</p></details></div>
<div><div class="card pad"><h2>文档</h2>{_docs_list(docs)}</div><div class="card pad" style="margin-top:14px"><h2>文本工作流</h2><p class="muted" style="margin-top:0">01 是逐段校正稿，02 是问答实录；改任意一份，同一段会同步到另一份。保存后可点“AI 校正文本”再看修改总览，通读确认后再生成 AI 报告。</p><div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn small" href="/session/{sid}/doc/{urllib.parse.quote('02_归一化转录.md')}">打开 02 问答实录</a>{changes_link}{ai_form}{confirm_html}</div></div></div></div>"""
    return _shell(title, body, "sessions")


def recordings_page(views: list[dict], linked: set[str]) -> str:
    rows = []
    for view in views:
        name = view.get("name", "")
        warning = view.get("warning") or ""
        if name in linked:
            action = f'<a class="btn small" href="/interviews/{_e(name)}">打开面试</a>'
            state = '<span class="pill recorded">已入库</span>'
        else:
            action = f'<form method="post" action="/recordings/{_e(name)}/import" style="margin:0"><button class="btn small" type="submit">入库并打开</button></form>'
            state = '<span class="pill">原始文件</span>'
        delete_link = f'<a class="btn small danger" href="/recordings/{urllib.parse.quote(name)}/delete">删除</a>'
        rows.append(
            f'<div class="card session-card"><div><h3>{_e(name)}</h3><div class="session-meta"><span>{_e((view.get("started_at") or "")[:16].replace("T", " "))}</span><span>对方 {float(view.get("system_seconds") or 0):.1f}s</span><span>我 {float(view.get("mic_seconds") or 0):.1f}s</span></div>{f"<div class=notice style=margin:8px_0_0>{_e(warning)}</div>" if warning else ""}</div><div class="session-side">{state}{action}{delete_link}</div></div>'
        )
    content = f'<div class="session-list">{"".join(rows)}</div>' if rows else '<div class="empty">还没有原始录音。</div>'
    body = f"""<div class="page-head"><div><div class="eyebrow">Recordings</div><h1>原始录音</h1><div class="sub">所有录音文件，包括还没入库的场次。</div></div><a class="btn primary" href="/">录一场</a></div>
<div class="toolbar"><span class="muted">共 {len(views)} 组</span></div>{content}"""
    return _shell("原始录音", body, "recordings")


def docs_page(groups: list[dict]) -> str:
    cards = []
    for group in groups:
        docs = group.get("docs") or []
        links = "".join(f'<a href="{_e(url)}">{_e(_doc_label(name))}</a>' for name, url in docs)
        cards.append(
            f"""<article class="card report-card" data-search="{_e((group.get('title') or '') + ' ' + (group.get('subtitle') or ''))}">
  <div class="report-card-head"><div><div class="report-card-title"><a href="/session/{urllib.parse.quote(group.get('sid',''))}">{_e(group.get('title') or '未命名面试')}</a></div>
  <div class="report-card-sub">{_e(group.get('subtitle') or '')}</div></div><div class="muted">{_e(group.get('date') or '')}</div></div>
  <div class="report-links">{links or '<span class="muted">还没有报告</span>'}</div></article>"""
        )
    content = f'<div class="report-list" id="doc-groups">{"".join(cards)}</div>' if cards else '<div class="empty">还没有生成报告。录音入库并转写后，报告会出现在这里。</div>'
    body = f"""<div class="page-head"><div><div class="eyebrow">Reports</div><h1>报告</h1><div class="sub">按面试场次分组；点标题进入该场的文档视图。</div></div><a class="btn" href="/cross">跨场共性分析</a></div>
<div class="toolbar"><input class="search" id="search" type="search" placeholder="搜索公司 / 岗位 / 轮次" aria-label="搜索报告"></div>{content}
<script>document.getElementById('search')?.addEventListener('input',function(){{const q=this.value.trim().toLowerCase();document.querySelectorAll('#doc-groups .report-card').forEach(function(c){{c.style.display=(c.dataset.search||'').toLowerCase().includes(q)?'':'none';}});}});</script>"""
    return _shell("报告", body, "docs")


def doc_page(meta: dict, docs: list[tuple[str, str]], current: str, content_html: str, message: str = "") -> str:
    sid = str(meta.get("id", ""))
    tabs = "".join(
        f'<a class="{"active" if name == current else ""}" href="{_e(url)}">{_e(_doc_label(name))}</a>'
        for name, url in docs
    )
    title = meta.get("company") or "未填写公司"
    raw_url = f"/session/{urllib.parse.quote(sid)}/files/{urllib.parse.quote(current)}?download=1"
    html_url = f"/session/{urllib.parse.quote(sid)}/files/{urllib.parse.quote(Path(current).with_suffix('.html').name)}?download=1"
    editable = current in {"01_原始转录.md", "02_归一化转录.md"}
    edit = f'<a class="btn small primary" href="/session/{urllib.parse.quote(sid)}/edit/{urllib.parse.quote(current)}">编辑文本</a>' if editable else ""
    delete = ""
    if current in {"03_问题与回答质量.md", "04_提升清单.md", "05_表达与状态分析.md", "06_综合复盘.md"}:
        delete = (
            f'<form method="post" action="/session/{urllib.parse.quote(sid)}/doc/{urllib.parse.quote(current)}/delete" style="margin:0" '
            f'onsubmit="return confirm(\'删除这份报告？会移到 archive/trash，仍可手动恢复。\')">'
            f'<button class="btn small danger" type="submit">删除</button></form>'
        )
    correct_form = (
        f'<form method="post" action="/session/{urllib.parse.quote(sid)}/correct" style="margin:0" '
        'onsubmit="return confirm(\'AI 校正会调用模型，重写 01/02，并把已有 03–06 标记为过期。继续？\')">'
        '<input type="hidden" name="force" value="1">'
        '<button class="btn small" type="submit">AI 校正文本</button></form>'
    )
    changes_link = (
        f'<a class="btn small" href="/session/{urllib.parse.quote(sid)}/changes">修改总览（{int(meta.get("correction_change_count") or 0)}）</a>'
        if meta.get("correction_change_count")
        else ""
    )
    stale = '<div class="notice">这份报告可能基于编辑前的文本；请点“重新生成 AI 报告”。</div>' if meta.get("reports_stale") else ""
    body = f"""<div class="page-head"><div><div class="eyebrow">Document</div><h1>{_e(title)}</h1><div class="sub">{_e(meta.get('role') or '未填写岗位')} · {_e(meta.get('round') or '未填写轮次')} · {_e(current)}</div></div><a class="btn" href="/session/{urllib.parse.quote(sid)}">返回这场面试</a></div>
{_message(message)}{stale}
<div class="doc-layout"><aside class="doc-side">{tabs}</aside>
<div class="doc-main"><div class="doc-toolbar">{edit}{correct_form}{changes_link}<form method="post" action="/session/{urllib.parse.quote(sid)}/regenerate" style="margin:0"><button class="btn small" type="submit">重新生成 AI 报告</button></form><span class="spacer"></span><a class="btn small ghost" href="{html_url}">下载离线 HTML</a><a class="btn small ghost" href="{raw_url}">下载 Markdown 原件</a>{delete}</div>
<article class="md">{content_html}</article></div></div>"""
    return _shell(_doc_label(current), body, "docs")


def edit_page(meta: dict, docs: list[tuple[str, str]], current: str, segments: list[dict]) -> str:
    sid = str(meta.get("id", ""))
    rows = []
    for i, seg in enumerate(segments):
        speaker = seg.get("speaker", "unknown")
        options = "".join(
            f'<option value="{value}"{" selected" if speaker == value else ""}>{label}</option>'
            for value, label in (("interviewer", "面试官"), ("candidate", "我"), ("unknown", "未知"))
        )
        rows.append(
            f'<div class="seg"><div class="ts">{_e(f"{float(seg.get(chr(115)+chr(116)+chr(97)+chr(114)+chr(116), 0)):.1f}s")}</div>'
            f'<select name="speaker_{i}" aria-label="第 {i + 1} 段说话人">{options}</select>'
            f'<textarea name="text_{i}" rows="2" aria-label="第 {i + 1} 段文本">{_e(seg.get("text", ""))}</textarea></div>'
        )
    note = (
        "01 是逐段校正稿：保存时同一段会同步写入 02 问答实录；旧 AI 报告会标记为过期。"
        if current == "01_原始转录.md"
        else "02 是问答实录：保存时同一段会同步写入 01 校正稿；旧 AI 报告会标记为过期。"
    )
    body = f"""<div class="page-head"><div><div class="eyebrow">Editor</div><h1>{_e(_doc_label(current))}</h1><div class="sub">{_e(meta.get('company') or '未填写公司')} · {_e(meta.get('role') or '未填写岗位')} · 共 {len(segments)} 段</div></div><a class="btn" href="{_doc_url(sid, current)}">取消</a></div>
<form method="post" action="/session/{urllib.parse.quote(sid)}/edit/{urllib.parse.quote(current)}">
<div class="savebar"><span class="muted">{_e(note)}</span><span class="spacer"></span><button class="btn primary" type="submit">保存文本</button></div>
<div class="editor">{''.join(rows) or '<div class="empty">没有可编辑的文本</div>'}</div>
</form>"""
    return _shell(f"编辑 {_doc_label(current)}", body, "docs")


def _diff_parts(old: str, new: str, side: str) -> str:
    import difflib

    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    out: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            out.append(_e(old[i1:i2]))
        elif tag == "delete":
            if side == "old":
                out.append(f"<del>{_e(old[i1:i2])}</del>")
        elif tag == "insert":
            if side == "new":
                out.append(f"<ins>{_e(new[j1:j2])}</ins>")
        elif tag == "replace":
            if side == "old":
                out.append(f"<del>{_e(old[i1:i2])}</del>")
            else:
                out.append(f"<ins>{_e(new[j1:j2])}</ins>")
    return "".join(out)


def _fmt_change_time(value: object) -> str:
    try:
        total = int(float(value))
    except (TypeError, ValueError):
        total = 0
    return f"{total // 60:02d}:{total % 60:02d}"


def changes_page(meta: dict, payload: dict, message: str = "") -> str:
    sid = str(meta.get("id", ""))
    changes = payload.get("changes") or []
    cards = []
    for change in changes:
        speaker = {"interviewer": "面试官", "candidate": "我"}.get(change.get("speaker"), "未知")
        before = str(change.get("before") or "")
        after = str(change.get("after") or "")
        cards.append(
            f"""<div class="change-row">
  <div><div class="change-meta"><b>{speaker}</b><span>第 {int(change.get('index', 0)) + 1} 段</span><span>{_fmt_change_time(change.get('start'))}</span></div>
  <div class="change-label">修改前</div><div class="change-text del">{_diff_parts(before, after, 'old')}</div></div>
  <div><div class="change-meta"><b>{speaker}</b><span>第 {int(change.get('index', 0)) + 1} 段</span><span>{_fmt_change_time(change.get('start'))}</span></div>
  <div class="change-label">修改后</div><div class="change-text ins">{_diff_parts(before, after, 'new')}</div></div>
</div>"""
        )
    body_cards = "".join(cards) or '<div class="empty">这次没有检测到文本差异。</div>'
    confirm = ""
    if meta.get("status") == "transcribed":
        confirm = (
            f'<form method="post" action="/session/{sid}/confirm" style="margin:0">'
            '<input type="hidden" name="next" value="changes">'
            '<button class="btn primary" type="submit">我已通读，确认 01/02</button></form>'
        )
    body = f"""<div class="page-head"><div><div class="eyebrow">AI changes</div><h1>本次 AI 修改总览</h1><div class="sub">{_e(meta.get('company') or '未填写公司')} · {_e(payload.get('created_at') or '')} · 模型 {_e(payload.get('model') or '未知')}</div></div><a class="btn" href="/session/{sid}">返回这场面试</a></div>
{_message(message)}
<div class="diff-stats"><span>共改动 {len(changes)} 段</span><span>修改前 {int(payload.get('before_segments') or 0)} 段</span><span>修改后 {int(payload.get('after_segments') or 0)} 段</span>{_stats_html(meta.get('correction_stats'))}</div>
<div class="notice">AI 仍有漏改和改错的可能。请逐条看高亮，确认后再用于 AI 复盘；修改记录只保存在本机。</div>
<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px">{confirm}<a class="btn" href="/session/{sid}/edit/{urllib.parse.quote('02_归一化转录.md')}">继续人工修改 02</a></div>
{body_cards}"""
    return _shell("AI 修改总览", body, "sessions")


def delete_recording_page(
    name: str, linked: list[dict], file_count: int, message: str = "", error: str = ""
) -> str:
    linked_html = "".join(
        f'<li>{_e(item.get("company") or "未填写公司")} · {_e(item.get("role") or "未填写岗位")} · '
        f'<span class="muted">{_e(item.get("id") or "")}</span></li>'
        for item in linked
    )
    warning = ""
    if linked:
        warning = (
            f'<div class="notice">这会同时删除 {len(linked)} 场由它生成的面试会话（含 01/02 和报告），'
            '但文件会先移到 data/trash，仍可手动恢复。</div>'
        )
    err = f'<div class="notice" style="border-color:#efcfc9;background:#fff8f6;color:#8f1d12">{_e(error)}</div>' if error else ""
    body = f"""<div class="page-head"><div><div class="eyebrow">Delete recording</div><h1>删除录音</h1><div class="sub">{_e(name)}</div></div><a class="btn" href="/recordings">返回原始录音</a></div>
{_message(message)}{err}
<div class="danger-box">
  <h2>请先核对</h2>
  <p>即将删除 <b>{int(file_count)}</b> 个原始文件（system/mic/full/mixed 和 json）。</p>
  {warning}
  {f'<ul>{linked_html}</ul>' if linked_html else '<p class="muted">没有关联的面试会话，只删除原始文件。</p>'}
  <form method="post" action="/recordings/{urllib.parse.quote(name)}/delete" onsubmit="return confirm('最后一次确认：删除这组录音？移到 data/trash，不直接永久删除。')">
    <label class="field"><span class="muted">请输入完整录音编号以确认</span>
    <input class="confirm-input" id="confirm-name" name="confirm_name" autocomplete="off" placeholder="{_e(name)}" required></label>
    <button class="btn danger" id="delete-recording-btn" type="submit" disabled>确认删除</button>
  </form>
</div>
<script>
(function(){{
  const want = {json.dumps(name, ensure_ascii=False)};
  const input = document.getElementById('confirm-name');
  const btn = document.getElementById('delete-recording-btn');
  function sync(){{ btn.disabled = input.value.trim() !== want; }}
  input.addEventListener('input', sync); sync();
}})();
</script>"""
    return _shell("删除录音", body, "recordings")


def status_page(meta: dict, stage: str, progress: int, message: str = "", error: str = "") -> str:
    title = meta.get("company") or "面试"
    if error:
        inner = f'<div class="notice" style="white-space:pre-wrap">{_e(error[-4000:])}</div>'
    else:
        inner = f'<p class="muted">阶段：<b>{_e(stage)}</b>（{int(progress)}%）</p><p class="muted">{_e(message)}</p><p class="muted">页面每 4 秒自动刷新。</p>'
    body = f"""<div class="page-head"><div><div class="eyebrow">Processing</div><h1>{_e(title)}</h1><div class="sub">{'处理失败' if error else '正在处理'}</div></div><a class="btn" href="/sessions">返回面试库</a></div><div class="card pad">{inner}</div>"""
    page = _shell(title, body, "sessions")
    if not error:
        page = page.replace("</head>", '<meta http-equiv="refresh" content="4"></head>')
    return page


def memory_page(
    profile: dict,
    entries: list[dict],
    message: str = "",
    error: str = "",
    stats: dict | None = None,
    source_text: str = "",
) -> str:
    """背景记忆 + 术语审核页。候选词不会自动进入 AI 提示词。"""
    stats = stats or {}
    p = profile or {}

    def lines(items) -> str:
        return "\n".join(str(x) for x in (items or []))

    rows = []
    for item in entries:
        wrong = str(item.get("wrong") or "")
        right = str(item.get("right") or "")
        status = str(item.get("status") or "candidate")
        label = {"trusted": "已启用", "blocked": "禁用", "candidate": "待确认"}.get(status, status)
        actions = []
        if status != "trusted":
            actions.append(
                f'<form method="post" action="/memory/terms/approve"><input type="hidden" name="wrong" value="{_e(wrong)}"><button class="btn small primary" type="submit">启用</button></form>'
            )
        if status != "candidate":
            actions.append(
                f'<form method="post" action="/memory/terms/candidate"><input type="hidden" name="wrong" value="{_e(wrong)}"><button class="btn small" type="submit">设为候选</button></form>'
            )
        if status != "blocked":
            actions.append(
                f'<form method="post" action="/memory/terms/block"><input type="hidden" name="wrong" value="{_e(wrong)}"><button class="btn small" type="submit">禁用</button></form>'
            )
        actions.append(
            f'<form method="post" action="/memory/terms/delete" onsubmit="return confirm(\'删除词条 {_e(wrong)}？\')"><input type="hidden" name="wrong" value="{_e(wrong)}"><button class="btn small danger" type="submit">删除</button></form>'
        )
        rows.append(
            f'<div class="term-row"><div><b>{_e(wrong)}</b><span class="term-arrow">→</span><b>{_e(right)}</b>'
            f'<div class="term-meta">{label} · 出现 {int(item.get("count") or 1)} 次 · {_e(item.get("source") or "ai")}</div></div>'
            f'<div class="term-actions">{"".join(actions)}</div></div>'
        )
    term_list = "".join(rows) or '<div class="empty">还没有术语候选。编辑文本或运行 AI 校正后会出现在这里。</div>'
    body = f"""<div class="page-head"><div><div class="eyebrow">Memory</div><h1>记忆与术语</h1>
<div class="sub">这里的背景和词条只用于 AI 校正；候选词不会自动进入提示词。每场面试的公司、岗位和轮次会自动带入上下文。</div></div><a class="btn" href="/sessions">返回面试库</a></div>
{_message(message)}
{f'<div class="notice" style="border-color:#efcfc9;background:#fff8f6;color:#8f1d12">{_e(error)}</div>' if error else ''}
<div class="card pad" style="margin-bottom:16px">
  <div class="card-head"><h2>AI 提取背景</h2><span class="muted">直接说一段，或输入文字</span></div>
  <div class="voice-recorder">
    <button class="btn primary" id="voice-start" type="button">直接说一段</button>
    <span class="muted" id="voice-status">点一下开始录音，再点一次停止并自动转写</span>
  </div>
  <form id="voice-submit" method="post" action="/memory/voice" enctype="multipart/form-data" hidden>
    <input type="file" name="audio" id="voice-file">
  </form>
  <form method="post" action="/memory/extract">
    <label class="field"><span>粘贴一段自我介绍、简历片段或项目说明</span><textarea name="text" rows="4" placeholder="例如：我是做 AI Agent 开发的，主要用 Java、Spring、PgSQL 和 Elasticsearch，做过知识库和 RAG 项目……"></textarea></label>
    <div class="form-actions"><button class="btn primary" type="submit">AI 提取背景</button></div>
  </form>
  <details style="margin-top:14px"><summary class="muted">上传已有语音文件（备用）</summary>
    <form method="post" action="/memory/voice" enctype="multipart/form-data" style="margin-top:10px">
      <label class="field"><span>选择语音文件（先由本地 large-v3 转成文字，再 AI 提取）</span><input type="file" name="audio" accept=".wav,.m4a,.mp3,.aac,.webm,.ogg,.flac"></label>
      <div class="form-actions"><button class="btn" type="submit">转写并提取</button></div>
    </form>
  </details>
  <p class="muted" style="margin:12px 0 0">提取结果只预填下面的表单，<b>不会自动保存</b>；请核对后点“保存背景”。large-v3 只负责语音转文字，字段是 AI 抽取的。禁改词需要你自己确认。</p>
  {f'<details style="margin-top:10px"><summary class="muted">查看本次提取来源（{len(source_text)} 字）</summary><pre style="white-space:pre-wrap;line-height:1.7;font-size:13px">{_e(source_text[:6000])}</pre></details>' if source_text else ''}
</div>
<div class="card pad">
  <div class="card-head"><h2>面试背景</h2><span class="muted">只填关键词，不要贴整份简历</span></div>
  <form method="post" action="/memory">
    <label class="field"><span>目标岗位方向</span><input name="role_focus" value="{_e(p.get('role_focus') or '')}" placeholder="例如：后端 / AI Agent 开发"></label>
    <label class="field"><span>技术栈 / 关键词（逗号或换行分隔）</span><textarea name="stacks" placeholder="Java, Spring, MySQL, Redis">{_e(lines(p.get('stacks')))}</textarea></label>
    <label class="field"><span>项目 / 业务关键词</span><textarea name="projects" placeholder="知识库、RAG、工单系统">{_e(lines(p.get('projects')))}</textarea></label>
    <label class="field"><span>常用正确术语</span><textarea name="terms" placeholder="PgSQL, Elasticsearch, ReAct, Plan">{_e(lines(p.get('terms')))}</textarea></label>
    <label class="field"><span>不要仅凭词形硬改的词</span><textarea name="blocked" placeholder="Go, Plan, ReAct">{_e(lines(p.get('blocked')))}</textarea></label>
    <div class="form-actions"><button class="btn primary" type="submit">保存背景</button></div>
  </form>
</div>
<div class="card pad" style="margin-top:16px">
  <div class="card-head"><h2>术语审核</h2><span class="muted">已启用 {sum(1 for e in entries if e.get('status') == 'trusted')} 个 · 待确认 {sum(1 for e in entries if (e.get('status') or 'candidate') == 'candidate')} 个</span></div>
  <form method="post" action="/memory/terms/add" class="term-add">
    <input name="wrong" placeholder="误写（至少 2 字）" required><span>→</span><input name="right" placeholder="正确写法" required>
    <button class="btn small primary" type="submit">手动添加</button>
  </form>
  <div class="term-list">{term_list}</div>
</div>
<script>
(() => {{
  const btn = document.getElementById("voice-start");
  const status = document.getElementById("voice-status");
  const form = document.getElementById("voice-submit");
  const file = document.getElementById("voice-file");
  if (!btn || !status || !form || !file) return;
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {{
    btn.disabled = true;
    status.textContent = "当前浏览器不支持直接录音，请用下面的上传语音";
    return;
  }}
  let rec = null, stream = null, chunks = [], timer = null, started = 0;
  const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find(t => MediaRecorder.isTypeSupported?.(t)) || "";
  const stop = () => {{
    if (rec && rec.state !== "inactive") rec.stop();
  }};
  btn.addEventListener("click", async () => {{
    if (rec && rec.state === "recording") {{ stop(); return; }}
    try {{
      stream = await navigator.mediaDevices.getUserMedia({{ audio: true }});
      chunks = [];
      rec = new MediaRecorder(stream, mime ? {{ mimeType: mime }} : undefined);
      rec.ondataavailable = e => {{ if (e.data.size) chunks.push(e.data); }};
      rec.onstop = () => {{
        clearInterval(timer);
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(chunks, {{ type: rec.mimeType || "audio/webm" }});
        const ext = blob.type.includes("mp4") ? "mp4" : "webm";
        const f = new File([blob], "memory." + ext, {{ type: blob.type }});
        const dt = new DataTransfer(); dt.items.add(f); file.files = dt.files;
        btn.disabled = true; status.textContent = "正在本地转写并让 AI 提取，请稍等…";
        form.submit();
      }};
      rec.start();
      started = Date.now();
      btn.textContent = "停止并转文字";
      status.textContent = "录音中… 再点一次停止";
      timer = setInterval(() => {{ status.textContent = `录音中 ${{Math.floor((Date.now() - started) / 1000)}} 秒…`; }}, 1000);
    }} catch (e) {{
      status.textContent = "无法使用麦克风：" + (e.message || e.name);
      if (stream) stream.getTracks().forEach(t => t.stop());
    }}
  }});
}})();
</script>"""
    return _shell("记忆与术语", body, "memory")
