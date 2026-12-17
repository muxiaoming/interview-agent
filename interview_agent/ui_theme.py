"""Shared chrome for the workbench and management pages.

The sidebar lives in a single place so every page has exactly the same
geometry, typography and active state. ``SPA_JS`` keeps that sidebar mounted
while only the ``main`` area is swapped.
"""
from __future__ import annotations

RAIL_CSS = r"""
:root{--bg:#f3f0e8;--surface:#fffdf8;--surface-2:#faf7ef;--surface-soft:#faf7ef;--ink:#1b211e;--muted:#67746e;--line:#e3ddd1;--accent:#0d6b5f;--accent-strong:#084f46;--accent-soft:#e6f2ee;--gold:#b8873f;--danger:#b42318;--danger-soft:#fef3f2;--ok:#0b6b5a;--warn:#9a5b0a;--shadow:0 10px 30px rgba(35,40,34,.06);--radius:16px}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 "Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
button,input,textarea,select{font:inherit}
.app{display:grid;grid-template-columns:232px minmax(0,1fr);min-height:100vh}
.rail{position:sticky;top:0;align-self:start;height:100vh;padding:26px 18px 20px;background:#17211d;color:#eef3ef;display:flex;flex-direction:column;gap:28px}
.brand{display:flex;gap:11px;align-items:center;color:#fff;font-weight:700;letter-spacing:.02em}
.brand:hover{text-decoration:none}
.brand-mark{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:var(--accent);color:#fff}
.brand-mark svg{width:19px;height:19px}
.brand small{display:block;color:#aebdb6;font-size:11px;font-weight:400;letter-spacing:0}
.nav{display:flex;flex-direction:column;gap:4px}
.nav a{display:flex;align-items:center;gap:9px;padding:10px 12px;border-radius:10px;color:#c9d6d0;font-size:14px;width:100%;justify-content:flex-start}
.nav a:hover{background:rgba(255,255,255,.07);color:#fff;text-decoration:none}
.nav a.active{background:rgba(13,107,95,.35);color:#fff;font-weight:600}
.nav svg{width:17px;height:17px;opacity:.8;flex:none}
.rail-foot{margin-top:auto;color:#91a39b;font-size:12px;line-height:1.6;border-top:1px solid rgba(255,255,255,.1);padding-top:14px}
.main{min-width:0;padding:30px 38px 64px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:40px;padding:0 14px;border-radius:10px;border:1px solid var(--line);background:var(--surface);color:var(--ink);font-size:13px;font-weight:600;cursor:pointer;transition:background .15s,border-color .15s,transform .1s}
.btn:hover{border-color:#c8bfae;text-decoration:none;background:var(--surface-2)}
.btn:active{transform:translateY(1px)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.primary:hover{background:var(--accent-strong)}
.btn.danger{color:var(--danger);border-color:#efcfc9;background:#fff8f6}
.btn.danger:hover{background:#fdece8}
.btn.small{min-height:32px;padding:0 10px;font-size:12px;border-radius:8px}
.btn.ghost{background:transparent}
.btn:focus-visible,.nav a:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible{outline:3px solid rgba(13,107,95,.35);outline-offset:2px}
.pill{display:inline-flex;align-items:center;gap:5px;border-radius:99px;padding:3px 9px;font-size:11.5px;background:#eef2ef;color:#4a5a53;white-space:nowrap}
.pill::before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor;opacity:.7}
.pill.done{background:#e7f4ef;color:#0b6b5a}.pill.transcribed,.pill.confirmed{background:#fbf1df;color:#8a5a13}.pill.failed{background:#fdece8;color:#a8291d}
.pill.recorded{background:#e8f1f5;color:#256079}
@media(max-width:960px){.app{grid-template-columns:1fr}.rail{position:sticky;top:0;z-index:20;height:auto;padding:10px 14px;flex-direction:row;align-items:center;gap:10px;overflow-x:auto}.rail .brand{flex:0 0 auto}.rail .brand small,.rail-foot{display:none}.nav{flex-direction:row;gap:2px;flex-wrap:nowrap}.nav a{white-space:nowrap;padding:8px 10px;font-size:13px;width:auto}.main{padding:22px 16px 50px}}
"""

SPA_JS = r"""
(function () {
  if (window.__spaNav) return;
  window.__spaNav = true;
  let seq = 0;

  function cleanup() {
    if (typeof window.__homeCleanup === "function") {
      try { window.__homeCleanup(); } catch (e) {}
      window.__homeCleanup = null;
    }
  }

  function shouldSkip(a, url) {
    if (!a || !url) return true;
    if (a.target && a.target !== "_self") return true;
    if (a.hasAttribute("download") || a.hasAttribute("data-no-spa")) return true;
    if (url.origin !== location.origin) return true;
    if (url.pathname === location.pathname && url.search === location.search) return true;
    if (url.hash && url.pathname === location.pathname) return true;
    if (/^\/(?:session\/[^/]+\/files\/|session\/[^/]+\/media\/|media\/|api\/|cross\/file\b)/.test(url.pathname)) return true;
    if (/\.(?:md|wav|mp3|m4a|aac|webm|ogg|json|zip|png|jpe?g)$/i.test(url.pathname)) return true;
    return false;
  }

  async function navigate(url, push) {
    const mine = ++seq;
    try {
      const res = await fetch(url.href, {
        headers: { "X-Requested-With": "spa", "Accept": "text/html" },
        credentials: "same-origin"
      });
      const type = res.headers.get("content-type") || "";
      if (!res.ok || !type.includes("text/html")) throw new Error("not html");
      const text = await res.text();
      if (mine !== seq) return;
      const next = new DOMParser().parseFromString(text, "text/html");
      const nextMain = next.querySelector("main.main");
      if (!nextMain) throw new Error("no main");
      cleanup();
      const curMain = document.querySelector("main.main");
      if (!curMain) { location.href = url.href; return; }
      curMain.replaceWith(document.importNode(nextMain, true));
      const nextNav = next.querySelector(".rail .nav");
      const curNav = document.querySelector(".rail .nav");
      if (nextNav && curNav) curNav.innerHTML = nextNav.innerHTML;
      const nextStyle = next.querySelector("style");
      const curStyle = document.querySelector("style");
      if (nextStyle && curStyle) curStyle.textContent = nextStyle.textContent;
      document.title = next.title || document.title;
      next.querySelectorAll("main.main script, body > script").forEach(function (src) {
        if (src.id === "spa-nav" || src.dataset.spa === "1") return;
        if (!src.textContent.trim()) return;
        const el = document.createElement("script");
        el.textContent = src.textContent;
        document.body.appendChild(el);
        el.remove();
      });
      if (push) history.pushState({ spa: true }, "", url.href);
      window.scrollTo(0, 0);
    } catch (e) {
      location.href = url.href;
    }
  }

  document.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const a = event.target.closest ? event.target.closest("a[href]") : null;
    if (!a) return;
    let url;
    try { url = new URL(a.href, location.href); } catch (e) { return; }
    if (shouldSkip(a, url)) return;
    event.preventDefault();
    navigate(url, true);
  });

  window.addEventListener("popstate", function () {
    const url = new URL(location.href);
    navigate(url, false);
  });
})();
"""
