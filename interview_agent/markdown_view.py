"""安全的 Markdown 渲染，供 Web 页面直接展示报告。"""
from __future__ import annotations

from html import escape

import bleach
import markdown

_TAGS = {
    "a", "blockquote", "br", "code", "em", "h1", "h2", "h3", "h4", "h5", "h6",
    "hr", "li", "ol", "p", "pre", "strong", "table", "tbody", "td", "th",
    "thead", "tr", "ul",
}
_ATTRS = {
    "a": ["href", "title"],
    "th": ["align"],
    "td": ["align"],
    "code": ["class"],
}


def render_markdown(text: str) -> str:
    """把本地生成的 Markdown 转成可嵌入页面的安全 HTML。"""
    html = markdown.markdown(
        text or "",
        extensions=["tables", "fenced_code", "sane_lists", "nl2br"],
        output_format="html5",
    )
    return bleach.clean(
        html,
        tags=_TAGS,
        attributes=_ATTRS,
        protocols=["http", "https", "mailto"],
        strip=True,
    )


_REPORT_CSS = r"""
:root{color-scheme:light;--bg:#eef2f6;--card:#fff;--ink:#18222d;--muted:#667085;--accent:#0f766e;--line:#dfe5eb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.75 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
.page{max-width:940px;margin:0 auto;padding:34px 24px 64px}
.report-head{margin:0 0 18px;padding:26px 30px 22px;background:linear-gradient(135deg,#0f766e,#115e59);color:#fff;border-radius:18px;box-shadow:0 12px 32px rgba(16,24,40,.12)}
.report-kicker{font-size:12px;letter-spacing:.16em;opacity:.8;text-transform:uppercase}
.report-head h1{margin:8px 0 6px;font-size:30px;line-height:1.25}
.report-sub{margin:0;font-size:13px;opacity:.88}
.report-card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:34px 40px;box-shadow:0 6px 24px rgba(16,24,40,.06)}
.md{max-width:920px;color:#24303d;font-size:15px;line-height:1.8}
.md h1{font-size:27px;line-height:1.35;margin:0 0 18px;color:#17212b}
.md h2{font-size:21px;margin:30px 0 10px;padding-bottom:7px;border-bottom:1px solid #e6ebf0;color:#17212b}
.md h3{font-size:17px;margin:25px 0 8px;color:#1f2d3a}
.md p{margin:10px 0}
.md ul,.md ol{margin:10px 0;padding-left:25px}
.md li{margin:5px 0}
.md strong{color:#111827}
.md blockquote{margin:16px 0;padding:11px 16px;border-left:4px solid var(--accent);background:#f3faf8;color:#3f4c58;border-radius:0 8px 8px 0}
.md blockquote p{margin:4px 0}
.md table{width:100%;border-collapse:collapse;margin:16px 0;font-size:13.5px;display:block;overflow-x:auto}
.md th,.md td{border:1px solid #dfe5eb;padding:9px 11px;text-align:left;vertical-align:top}
.md th{background:#f4f7fa;font-weight:650;white-space:nowrap}
.md tr:nth-child(even) td{background:#fafcfd}
.md code{background:#f1f4f7;border-radius:4px;padding:2px 5px;font-family:Consolas,Menlo,monospace;font-size:.92em}
.md pre{background:#111827;color:#e5e7eb;padding:13px 15px;border-radius:9px;overflow-x:auto}
.md pre code{background:transparent;color:inherit;padding:0}
.md hr{border:0;border-top:1px solid #e5eaf0;margin:24px 0}
.md a{color:var(--accent);text-decoration:underline}
.report-foot{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:18px;color:var(--muted);font-size:12px}
.report-foot button{border:1px solid var(--line);border-radius:8px;background:#fff;padding:8px 13px;color:#344054;font:inherit;cursor:pointer}
@media(max-width:700px){.page{padding:18px 12px 40px}.report-head{padding:22px 20px;border-radius:14px}.report-head h1{font-size:24px}.report-card{padding:22px 18px;border-radius:14px}.md{font-size:14.5px}.md table{font-size:12.5px}}
@media print{body{background:#fff}.page{max-width:none;padding:0}.report-head{border-radius:0;box-shadow:none}.report-card{border:0;box-shadow:none;padding:0}.report-foot{display:none}}
"""


def render_standalone_html(title: str, subtitle: str, content_html: str) -> str:
    """生成可离线双击打开的完整报告 HTML，和网页版使用同一套安全渲染。"""
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title>
<style>{_REPORT_CSS}</style></head>
<body><main class="page">
  <header class="report-head">
    <div class="report-kicker">INTERVIEW REVIEW</div>
    <h1>{escape(title)}</h1>
    <p class="report-sub">{escape(subtitle)}</p>
  </header>
  <section class="report-card"><article class="md">{content_html}</article></section>
  <div class="report-foot">
    <span>面试复盘 · 本地生成 · 无需联网</span>
    <button type="button" onclick="window.print()">打印 / 另存为 PDF</button>
  </div>
</main></body></html>"""
