"""下载 faster-whisper large-v3 到 data/models（ModelScope 镜像）。

用法：
    .venv\\Scripts\\python.exe scripts\\download_model.py

只下载 large-v3；模型约 3.1 GB。已存在的文件会跳过。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://www.modelscope.cn/models/pengzhendong/faster-whisper-large-v3/resolve/master/"
DEST = ROOT / "data" / "models" / "faster-whisper-large-v3"
FILES = [
    "config.json",
    "preprocessor_config.json",
    "tokenizer.json",
    "vocabulary.json",
    "model.bin",
]


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(120, connect=30)) as client:
        for name in FILES:
            target = DEST / name
            if target.exists() and target.stat().st_size > 0:
                print(f"skip {name} ({target.stat().st_size} bytes)", flush=True)
                continue
            part = target.with_name(target.name + ".part")
            print(f"start {name}", flush=True)
            t0 = time.time()
            got = 0
            last = 0
            with client.stream("GET", BASE + name) as resp:
                resp.raise_for_status()
                with part.open("wb") as f:
                    for block in resp.iter_bytes(1024 * 512):
                        f.write(block)
                        got += len(block)
                        if got - last >= 256 * 1024 * 1024:
                            last = got
                            print(
                                f"{name} {got / 1e6:.0f} MB "
                                f"{got / 1e6 / max(0.1, time.time() - t0):.1f} MB/s",
                                flush=True,
                            )
            part.replace(target)
            print(f"done {name} ({got} bytes, {time.time() - t0:.1f}s)", flush=True)
    print(f"model dir: {DEST}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
