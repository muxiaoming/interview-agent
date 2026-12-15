"""会话存储：一场面试一个目录。"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import config
from .textutil import slugify

STATUS_STAGES = ["created", "transcribing", "normalizing", "transcribed", "analyzing", "reporting", "done", "failed"]


@dataclass
class Session:
    id: str
    dir: Path
    meta: dict

    def path(self, name: str) -> Path:
        return self.dir / name

    @property
    def status(self) -> dict:
        p = self.path("status.json")
        if not p.exists():
            return {"stage": "created", "progress": 0, "message": "", "error": ""}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {"stage": "created", "progress": 0, "message": "", "error": ""}

    @property
    def done(self) -> bool:
        return self.status.get("stage") == "done"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _unique_dir(base: Path, sid: str) -> tuple[str, Path]:
    candidate = base / sid
    n = 2
    while candidate.exists():
        candidate = base / f"{sid}-{n}"
        n += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate.name, candidate


def create(
    data_dir: str | Path | None = None,
    company: str = "",
    role: str = "",
    round_: str = "",
    source_name: str = "",
) -> Session:
    base = config.sessions_dir(data_dir)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    raw_label = "-".join(x for x in [slugify(company, 12), slugify(role, 12), slugify(round_, 8)] if x)
    # 会话 ID 只用 ASCII，避免 PowerShell/URL/MCP 里的编码问题；公司岗位在 meta 里。
    label = re.sub(r"[^A-Za-z0-9_-]+", "", raw_label).strip("-_")
    seed = f"{company}|{role}|{round_}|{source_name}|{stamp}"
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:6]
    sid = f"{stamp}_{label[:20]}" if label else f"{stamp}_{digest}"
    sid, d = _unique_dir(base, sid)
    meta = {
        "id": sid,
        "created_at": _now(),
        "company": company,
        "role": role,
        "round": round_,
        "source_name": source_name,
        "duration_sec": 0.0,
        "llm_used": False,
        "normalization": "rules",
        "version": "0.1.0",
    }
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    sess = Session(sid, d, meta)
    set_status(sess, "created", 0, "会话已创建")
    return sess


def load(data_dir: str | Path | None, sid: str) -> Session:
    d = config.sessions_dir(data_dir) / sid
    if not d.exists():
        raise FileNotFoundError(f"会话不存在: {sid}")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return Session(sid, d, meta)


def save_meta(sess: Session) -> None:
    sess.path("meta.json").write_text(json.dumps(sess.meta, ensure_ascii=False, indent=2), encoding="utf-8")


def set_status(sess: Session, stage: str, progress: int, message: str = "", error: str = "") -> None:
    payload = {
        "stage": stage,
        "progress": max(0, min(100, int(progress))),
        "message": message,
        "error": error,
        "updated_at": _now(),
    }
    sess.path("status.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def list_sessions(data_dir: str | Path | None = None) -> list[Session]:
    base = config.sessions_dir(data_dir)
    out: list[Session] = []
    for d in sorted(base.iterdir(), reverse=True):
        if not d.is_dir() or not (d / "meta.json").exists():
            continue
        try:
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        out.append(Session(d.name, d, meta))
    return out
