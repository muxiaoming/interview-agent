"""安全的 Markdown 渲染，供 Web 页面直接展示报告。"""
from __future__ import annotations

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
