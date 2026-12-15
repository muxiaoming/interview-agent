"""Interview / recording management pages."""
from __future__ import annotations

import html
from pathlib import Path

MANAGE_CSS = r"""
:root{--bg:#f4f6f8;--card:#fff;--line:#dfe4ea;--text:#1d2733;--muted:#6b7785;--accent:#0f766e;--accent-soft:#e6f4f1;--warn:#9a6700;--danger:#b42318}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.topbar{height:54px;background:#fff;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:22px;padding:0 28px;position:sticky;top:0;z-index:5}
.brand{font-weight:700;font-size:15px;color:var(--text);display:flex;align-items:center;gap:8px}.brand-mark{width:26px;height:26px;border-radius:7px;background:var(--accent);color:#fff;display:grid;place-items:center;font-size:13px}
.nav{display:flex;gap:18px;font-size:13px}.nav a{color:#52606d}.nav a.active{color:var(--accent);font-weight:600}
.spacer{flex:1}.privacy{font-size:12px;color:var(--muted)}
.wrap{max-width:1180px;margin:0 auto;padding:24px 28px 48px}
.page-head{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:16px}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:0}.muted{color:var(--muted);font-size:12.5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.pad{padding:16px}.table{width:100%;border-collapse:collapse;font-size:13px}
.table th{text-align:left;color:var(--muted);font-weight:500;padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
.table td{padding:11px 12px;border-bottom:1px solid #eef1f4;vertical-align:top}.table tr:last-child td{border-bottom:0}
.table tr:hover td{background:#fafbfc}
.pill{display:inline-block;border-radius:99px;padding:2px 8px;font-size:11.5px;background:#eef2f6;color:#475467;white-space:nowrap}
.pill.recorded{background:var(--accent-soft);color:var(--accent)}.pill.done{background:#e8f5e9;color:#2e7d32}.pill.transcribing,.pill.transcribed{background:#fff4e5;color:var(--warn)}
.empty{padding:26px 16px;text-align:center;color:var(--muted)}
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:34px;padding:0 12px;border-radius:7px;border:1px solid var(--line);background:#fff;color:var(--text);font-size:13px;cursor:pointer}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}.btn:hover{text-decoration:none;border-color:#b8c2cc}
.grid{display:grid;grid-template-columns:1.45fr .75fr;gap:16px}@media(max-width:850px){.grid{grid-template-columns:1fr}}
.meta{display:grid;grid-template-columns:100px 1fr;gap:8px 12px;font-size:13px}.meta dt{color:var(--muted)}.meta dd{margin:0}
.audio-list{display:flex;flex-direction:column;gap:7px}.audio-row{display:grid;grid-template-columns:44px 1fr 62px;align-items:center;gap:8px;border:1px solid #edf0f3;border-radius:7px;padding:7px 9px}
.audio-row audio{width:100%;height:30px}.audio-row .dur{color:var(--muted);font-size:11.5px;text-align:right}
.doc{display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-bottom:1px solid #eef1f4}.doc:last-child{border-bottom:0}
.form-row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.form-row input{min-height:34px;border:1px solid var(--line);border-radius:7px;padding:0 10px;min-width:150px;font:inherit}.form-row textarea{width:100%;min-height:72px;border:1px solid var(--line);border-radius:7px;padding:8px 10px;font:inherit;resize:vertical}
.report-list{display:flex;flex-direction:column;gap:12px}.report-card{padding:16px 18px}.report-card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;margin-bottom:12px}.report-card-title{font-size:16px;font-weight:700}.report-card-sub{color:var(--muted);font-size:12.5px;margin-top:3px}
.report-links{display:flex;gap:8px;flex-wrap:wrap}.report-links a{border:1px solid var(--line);border-radius:7px;padding:6px 10px;background:#fff;font-size:12.5px;color:#344054}.report-links a:hover{border-color:var(--accent);color:var(--accent);text-decoration:none}
.doc-tabs{display:flex;gap:4px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin:16px 0 18px}.doc-tabs a{padding:9px 12px;border:1px solid transparent;border-bottom:0;border-radius:7px 7px 0 0;color:#52606d;font-size:13px}.doc-tabs a.active{background:#fff;border-color:var(--line);color:var(--accent);font-weight:600}.doc-tabs a:hover{text-decoration:none;color:var(--accent)}
.doc-actions{display:flex;gap:8px;align-items:center;margin-bottom:14px;flex-wrap:wrap}
.md{font-size:15px;line-height:1.78;color:#24303d;max-width:920px}.md h1{font-size:26px;line-height:1.3;margin:0 0 18px;color:#17212b}.md h2{font-size:20px;margin:28px 0 10px;padding-bottom:6px;border-bottom:1px solid #e6ebf0;color:#17212b}.md h3{font-size:16.5px;margin:24px 0 8px;color:#1f2d3a}.md p{margin:10px 0}.md ul,.md ol{margin:10px 0;padding-left:24px}.md li{margin:4px 0}.md strong{color:#111827}.md blockquote{margin:14px 0;padding:10px 14px;border-left:4px solid var(--accent);background:#f3faf8;color:#3f4c58}.md blockquote p{margin:4px 0}.md table{width:100%;border-collapse:collapse;margin:14px 0;font-size:13.5px;display:block;overflow-x:auto}.md th,.md td{border:1px solid #dfe5eb;padding:8px 10px;text-align:left;vertical-align:top}.md th{background:#f4f7fa;font-weight:600;white-space:nowrap}.md tr:nth-child(even) td{background:#fafcfd}.md code{background:#f1f4f7;border-radius:4px;padding:2px 5px;font-family:Consolas,Menlo,monospace;font-size:.92em}.md pre{background:#111827;color:#e5e7eb;padding:12px 14px;border-radius:8px;overflow-x:auto}.md pre code{background:transparent;color:inherit;padding:0}.md hr{border:0;border-top:1px solid #e5eaf0;margin:22px 0}.md a{color:var(--accent);text-decoration:underline}
@media(max-width:700px){.report-card-head{flex-direction:column}.md{font-size:14.5px}.md table{font-size:12.5px}}
"""


def _e(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


def _shell(title: str, body: str, active: str = "sessions") -> str:
    def nav(key: str, href: str, label: str) -> str:
        return f'<a class="{"active" if key == active else ""}" href="{href}">{label}</a>'

    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title)}</title><style>{MANAGE_CSS}</style></head>
<body>
<header class="topbar">
  <a class="brand" href="/"><span class="brand-mark">录</span>面试录音复盘</a>
  <nav class="nav">
    {nav("record", "/", "录音")}
    {nav("sessions", "/sessions", "录音库")}
    {nav("recordings", "/recordings", "原始录音")}
    {nav("docs", "/docs", "报告")}
    {nav("cross", "/cross", "跨场分析")}
  </nav>
  <span class="spacer"></span><span class="privacy">只在本机运行</span>
</header>
<main class="wrap">{body}</main></body></html>"""


def _status_label(status: str) -> str:
    labels = {
        "recorded": "已入库",
        "transcribing": "转写中",
        "normalizing": "整理中",
        "transcribed": "待确认转写",
        "confirmed": "已确认转写",
        "analyzing": "分析中",
        "reporting": "生成中",
        "done": "已完成",
        "failed": "失败",
    }
    cls = status if status in {"recorded", "transcribing", "transcribed", "done"} else ""
    return f'<span class="pill {cls}">{_e(labels.get(status, status or "未知"))}</span>'


def sessions_page(rows: list, doc_counts: dict[str, int] | None = None) -> str:
    doc_counts = doc_counts or {}
    body_rows = []
    for row in rows:
        iid = row["id"]
        docs = doc_counts.get(iid, 0)
        review = str(row["self_review"] or "").strip()
        review_html = (
            f'<span class="muted">{_e(review[:56])}{"…" if len(review) > 56 else ""}</span>'
            if review
            else '<span class="muted">未填写</span>'
        )
        body_rows.append(
            f"""<tr>
<td><a href="/interviews/{_e(iid)}"><strong>{_e(row["company"] or "未填写公司")}</strong></a><div class="muted">{_e(row["role"] or "未填写岗位")} · {_e(row["round"] or "未填写轮次")}</div></td>
<td>{_e((row["created_at"] or "")[:16].replace("T", " "))}</td>
<td>{review_html}</td>
<td>{_status_label(row["status"])}</td>
<td>{int(row["recording_count"] or 0)}</td>
<td>{int(docs)}</td>
</tr>"""
        )
    if body_rows:
        table = f"""<div class="card"><table class="table">
<thead><tr><th>面试</th><th>时间</th><th>自评</th><th>状态</th><th>录音文件</th><th>报告</th></tr></thead>
<tbody>{''.join(body_rows)}</tbody></table></div>"""
    else:
        table = '<div class="card empty">还没有面试。先录一场，或运行导入脚本。</div>'
    body = f"""<div class="page-head"><div><h1>录音库</h1><div class="muted">一场面试一条记录；原始分轨、转写和报告都挂在这里。</div></div><a class="btn primary" href="/">录一场</a></div>
<div class="toolbar"><span class="muted">共 {len(rows)} 场</span></div>
{table}"""
    return _shell("录音库", body, "sessions")


def interview_page(row, recordings: list, docs: list, message: str = "") -> str:
    iid = _e(row["id"])
    groups: dict[str, list] = {"system": [], "mic": [], "full": []}
    for r in recordings:
        groups.setdefault(r["kind"], []).append(r)
    blocks = []
    for kind, label in (("full", "整场录音（全程分轨）"), ("system", "对方（system 分段）"), ("mic", "我（mic 分段）")):
        items = groups.get(kind, [])
        if not items:
            continue
        rows_html = []
        for r in items:
            path = Path(r["path"])
            url = "/media/raw/" + html.escape(path.name, quote=True)
            rows_html.append(
                f"""<div class="audio-row"><span class="pill">{_e(path.name.split('.')[-2] if '.' in path.name else '')}</span>
<div><audio controls preload="none" src="{url}"></audio><div class="muted">{_e(path.name)}</div></div>
<span class="dur">{float(r["duration_sec"] or 0):.1f}s</span></div>"""
            )
        blocks.append(f"<div class='pad' style='padding-bottom:0'><h2>{_e(label)}</h2></div><div class='pad audio-list'>{''.join(rows_html)}</div>")
    if docs:
        doc_html = "".join(
            f'<div class="doc"><a href="/session/{_e(d[0])}/doc/{_e(d[1])}">{_e(_doc_label(d[1]))}</a><span class="muted">{_e(d[1])}</span></div>'
            for d in docs
        )
    else:
        doc_html = '<div class="empty">还没有报告。先转写这场面试，报告会出现在这里。</div>'
    msg = f'<div class="card pad" style="border-color:#f0c36d;background:#fff9ec;margin-bottom:12px">{_e(message)}</div>' if message else ""
    busy = row["status"] in {"transcribing", "normalizing", "analyzing", "reporting"}
    review = row["status"] == "transcribed"
    analyze_label = "分析中…" if busy else ("请先确认转写稿" if review else "生成 AI 复盘")
    analyze_disabled = " disabled" if (busy or review) else ""
    auto_refresh = "<script>setTimeout(() => location.reload(), 5000);</script>" if busy else ""
    noise_note = (
        '<div class="card pad" style="margin-top:14px;background:#fbfcfd">'
        '<div class="muted">为什么对方轨会有杂音/没听过的声音：system 轨录的是电脑“所有系统声音”'
        '（会议、网页、通知、其他 App 都会进来），不是只录会议；麦克风轨还会收到房间声和扬声器漏音。'
        '要更干净，需要在录音时静音其他 App、通知，并让会议输出和回环设备一致。</div></div>'
    )
    body = f"""{msg}<div class="page-head"><div><h1>{_e(row["company"] or "未填写公司")}</h1><div class="muted">{_e(row["role"] or "未填写岗位")} · {_e(row["round"] or "未填写轮次")} · {iid}</div></div><a class="btn" href="/sessions">返回录音库</a></div>
<div class="grid">
  <div><div class="card">{''.join(blocks) or '<div class="empty">没有登记录音</div>'}</div>{noise_note}</div>
  <div>
    <div class="card pad"><h2>基本信息</h2><dl class="meta">
      <dt>状态</dt><dd>{_status_label(row["status"])}</dd>
      <dt>同意录音</dt><dd>{'是' if row["consent"] else '否'}</dd>
      <dt>时长</dt><dd>{float(row["duration_sec"] or 0) / 60:.1f} 分钟</dd>
      <dt>原始目录</dt><dd>{_e(row["source_dir"])}</dd>
    </dl>
    <form method="post" action="/interviews/{iid}/edit"><div class="form-row">
      <input name="company" value="{_e(row["company"])}" placeholder="公司">
      <input name="role" value="{_e(row["role"])}" placeholder="岗位">
      <input name="round" value="{_e(row["round"])}" placeholder="轮次">
      <textarea name="self_review" placeholder="自己的评价：面试官水平、自己的表现、感觉结果…">{_e(row["self_review"] or "")}</textarea>
      <button class="btn primary" type="submit">保存</button>
    </div></form></div>
    <div class="card pad" style="margin-top:14px"><h2>复盘分析</h2>
      <p class="muted">分析属于这场面试：先转写，再由 AI 做术语校正、问答复盘和行动清单。需要配置 LLM_API_KEY；未配置会直接报错，不会退回规则版报告。录音文件不会上传，发送给 AI 的是转写文本。</p>
      {f'<form method="post" action="/interviews/{iid}/confirm"><p class="muted">当前是仅转写、未调用大模型的草稿。请先查看下方 02 问答实录；确认无误后再解锁 AI 复盘，避免把还没确认的文本直接交给大模型。</p><button class="btn primary" type="submit">确认转写稿</button></form>' if review else ''}
      <form method="post" action="/interviews/{iid}/analyze">
        <button class="btn primary" type="submit"{analyze_disabled}>{analyze_label}</button>
      </form>
      {'<p class="muted" style="margin:8px 0 0">正在处理，页面每 5 秒自动刷新。</p>' if busy else ''}
    </div>
    <div class="card pad" style="margin-top:14px"><h2>复盘报告</h2>{doc_html}</div>
  </div>
</div>{auto_refresh}"""
    return _shell(row["company"] or "面试详情", body, "sessions")


def recordings_page(views: list[dict], linked: set[str]) -> str:
    rows = []
    for view in views:
        name = view.get("name", "")
        sys_seconds = float(view.get("system_seconds") or 0)
        mic_seconds = float(view.get("mic_seconds") or 0)
        warning = view.get("warning") or ""
        if name in linked:
            action = f'<a class="btn" href="/interviews/{_e(name)}">打开面试</a>'
            state = '<span class="pill recorded">已入库</span>'
        else:
            action = (
                f'<form method="post" action="/recordings/{_e(name)}/import" style="margin:0">'
                f'<button class="btn" type="submit">入库并打开</button></form>'
            )
            state = '<span class="pill">原始文件</span>'
        rows.append(
            f"""<tr><td><strong>{_e(name)}</strong><div class="muted">{_e((view.get("started_at") or "")[:16].replace("T", " "))}</div></td>
<td>{sys_seconds:.1f}s</td><td>{mic_seconds:.1f}s</td><td>{state}</td>
<td>{_e(warning)}</td><td>{action}</td></tr>"""
        )
    table = f"""<div class="card"><table class="table"><thead><tr><th>录音</th><th>对方轨</th><th>我的轨</th><th>状态</th><th>提示</th><th></th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>""" if rows else '<div class="card empty">还没有原始录音。</div>'
    body = f"""<div class="page-head"><div><h1>原始录音</h1><div class="muted">这里显示所有录音文件，包括还没有生成面试会话的场次。</div></div><a class="btn primary" href="/">录一场</a></div>
<div class="toolbar"><span class="muted">共 {len(views)} 组原始录音</span></div>{table}"""
    return _shell("原始录音", body, "recordings")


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


def docs_page(groups: list[dict]) -> str:
    cards = []
    for group in groups:
        docs = group.get("docs") or []
        links = "".join(
            f'<a href="{_e(url)}">{_e(_doc_label(name))}</a>' for name, url in docs
        )
        title = group.get("title") or "未命名面试"
        sub = group.get("subtitle") or ""
        date = group.get("date") or ""
        cards.append(
            f"""<div class="card report-card">
  <div class="report-card-head"><div><div class="report-card-title">{_e(title)}</div><div class="report-card-sub">{_e(sub)}</div></div><div class="muted">{_e(date)}</div></div>
  <div class="report-links">{links or '<span class="muted">还没有报告</span>'}</div>
</div>"""
        )
    content = f'<div class="report-list">{"".join(cards)}</div>' if cards else '<div class="card empty">还没有生成报告。录音入库并转写后，报告会出现在这里。</div>'
    body = f"""<div class="page-head"><div><h1>报告</h1><div class="muted">按面试场次分组；点标题进入可视化报告。</div></div><a class="btn" href="/cross">跨场共性分析</a></div>{content}"""
    return _shell("报告", body, "docs")


def doc_page(meta: dict, docs: list[tuple[str, str]], current: str, content_html: str) -> str:
    sid = _e(meta.get("id", ""))
    tabs = []
    for name, url in docs:
        cls = " class=\"active\"" if name == current else ""
        tabs.append(f'<a{cls} href="{_e(url)}">{_e(_doc_label(name))}</a>')
    title = meta.get("company") or "未填写公司"
    role = meta.get("role") or "未填写岗位"
    round_ = meta.get("round") or "未填写轮次"
    date = (meta.get("created_at") or "")[:16].replace("T", " ")
    raw_url = f"/session/{sid}/files/{_e(current)}?download=1"
    html_url = f"/session/{sid}/files/{_e(Path(current).with_suffix('.html').name)}?download=1"
    body = f"""<div class="page-head"><div><h1>{_e(title)}</h1><div class="muted">{_e(role)} · {_e(round_)} · {_e(date)}</div></div><a class="btn" href="/docs">返回报告</a></div>
<div class="card pad">
  <div class="doc-tabs">{''.join(tabs)}</div>
  <div class="doc-actions"><span class="muted">{_e(current)}</span><a class="btn small ghost" href="{html_url}">下载离线 HTML</a><a class="btn small ghost" href="{raw_url}">下载 Markdown 原件</a><a class="btn small ghost" href="/interviews/{sid}">返回这场面试</a></div>
  <article class="md">{content_html}</article>
</div>"""
    return _shell(title, body, "docs")
