"""MCP 控制面：让 Agent 在对话里开始/停止录音、导入文件、取报告。

运行：python -m interview_agent.mcp_server
依赖：pip install mcp
注意：stdio 模式下不要把日志写到 stdout。
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

try:
    from mcp.server.fastmcp import FastMCP
except Exception as exc:  # noqa: BLE001
    raise SystemExit("缺少 mcp。安装：pip install mcp") from exc

from . import config, store  # noqa: E402
from .cross import run_cross  # noqa: E402

mcp = FastMCP("interview-agent")
_state: dict = {"proc": None, "out": None, "log": None, "ingest": None}


def _log(msg: str) -> None:
    print(msg, file=sys.stderr)


@mcp.tool()
def start_recording(
    label: str = "",
    auto: str = "",
    consent: bool = False,
    device: str = "",
    mic_device: str = "",
) -> str:
    """开始 Windows 双轨录音。必须显式传 consent=true（确认已告知同意）。"""
    if not consent:
        return json.dumps(
            {"ok": False, "error": "需要 consent=true：确认已告知面试官并符合当地录音法律。"},
            ensure_ascii=False,
        )
    if _state["proc"] and _state["proc"].poll() is None:
        return json.dumps({"ok": False, "error": "已经在录音", "out": _state["out"]}, ensure_ascii=False)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    name = f"{stamp}_{label}" if label else stamp
    out = config.raw_dir() / name
    out.parent.mkdir(parents=True, exist_ok=True)
    log = open(out.with_suffix(".log"), "w", encoding="utf-8")  # noqa: SIM115
    cmd = [sys.executable, "-m", "interview_agent.recorder", "--out", str(out), "--auto", auto, "--consent"]
    if device:
        cmd += ["--device", device]
    if mic_device:
        cmd += ["--mic-device", mic_device]
    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT),
        stdout=log,
        stderr=log,
    )
    _state.update({"proc": proc, "out": str(out), "log": log})
    _log(f"recording -> {out}")
    return json.dumps({"ok": True, "out": str(out), "pid": proc.pid}, ensure_ascii=False)


@mcp.tool()
def stop_recording() -> str:
    """停止录音并等待文件落盘。"""
    proc = _state.get("proc")
    out = _state.get("out")
    if not proc or proc.poll() is not None:
        return json.dumps({"ok": False, "error": "没有在录音"}, ensure_ascii=False)
    Path(f"{out}.stop").write_text("stop", encoding="utf-8")
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    log = _state.get("log")
    if log:
        try:
            log.close()
        except Exception:
            pass
    return json.dumps({"ok": True, "out": out}, ensure_ascii=False)


@mcp.tool()
def recording_status() -> str:
    """查看录音进程状态。"""
    proc = _state.get("proc")
    running = bool(proc and proc.poll() is None)
    return json.dumps({"running": running, "out": _state.get("out")}, ensure_ascii=False)


@mcp.tool()
def ingest_file(path: str, company: str = "", role: str = "", round: str = "", use_llm: bool = True) -> str:
    """异步导入音频/视频/转写 JSON，立即返回会话 ID；用 session_status 查进度。"""
    from pathlib import Path

    sess = store.create(company=company, role=role, round_=round, source_name=Path(path).name)
    log = open(sess.dir / "ingest.log", "w", encoding="utf-8")  # noqa: SIM115
    cmd = [
        sys.executable,
        str(ROOT / "cli.py"),
        "ingest",
        path,
        "--session-id",
        sess.id,
        "--company",
        company,
        "--role",
        role,
        "--round",
        round,
    ]
    if not use_llm:
        cmd.append("--no-llm")
    proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=log, stderr=log)
    _state["ingest"] = {"proc": proc, "session_id": sess.id, "log": log}
    return json.dumps(
        {"ok": True, "session_id": sess.id, "dir": str(sess.dir), "status": "running"},
        ensure_ascii=False,
    )


@mcp.tool()
def session_status(session_id: str) -> str:
    """查看导入/分析进度。"""
    try:
        sess = store.load(None, session_id)
    except FileNotFoundError:
        return json.dumps({"ok": False, "error": "会话不存在"}, ensure_ascii=False)
    return json.dumps(sess.status, ensure_ascii=False)


@mcp.tool()
def list_sessions() -> str:
    """列出已有会话。"""
    rows = [
        {
            "id": s.id,
            "stage": s.status.get("stage"),
            "company": s.meta.get("company"),
            "role": s.meta.get("role"),
            "created_at": s.meta.get("created_at"),
        }
        for s in store.list_sessions()
    ]
    return json.dumps(rows, ensure_ascii=False)


@mcp.tool()
def cross_analysis(use_llm: bool = True) -> str:
    """生成跨场共性分析。"""
    cross, path = run_cross(use_llm=use_llm)
    return json.dumps(
        {
            "ok": True,
            "path": str(path),
            "session_count": cross.get("session_count"),
            "llm_used": cross.get("llm_used"),
        },
        ensure_ascii=False,
    )


@mcp.tool()
def get_report(session_id: str, file_name: str = "06_综合复盘.md") -> str:
    """读取某场会话的报告文本。"""
    try:
        sess = store.load(None, session_id)
    except FileNotFoundError:
        return json.dumps({"ok": False, "error": "会话不存在"}, ensure_ascii=False)
    p = (sess.dir / Path(file_name).name).resolve()
    if sess.dir.resolve() not in p.parents or not p.exists():
        return json.dumps({"ok": False, "error": "报告不存在"}, ensure_ascii=False)
    text = p.read_text(encoding="utf-8")
    return text[:20000]


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
