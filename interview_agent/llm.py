"""OpenAI 兼容 LLM 客户端（DeepSeek / 通义 / Ollama 等）。

AI 报告模式（默认）必须配置 key；只有显式设置
INTERVIEW_REPORT_MODE=rules 才允许生成规则版报告。
"""
from __future__ import annotations

import json
import time
import os
import urllib.error
import urllib.request

from . import config
from .textutil import extract_json


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, enabled: bool = True):
        self.api_key = os.environ.get("LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
        self.base_url = (os.environ.get("LLM_BASE_URL") or config.LLM_DEFAULT_BASE_URL).rstrip("/")
        self.model = os.environ.get("LLM_MODEL") or config.LLM_DEFAULT_MODEL
        self.enabled = bool(enabled and self.api_key)
        self.usage = {
            "requests": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }

    @property
    def available(self) -> bool:
        return self.enabled

    def describe(self) -> str:
        if not self.available:
            return "未配置 LLM（设置 LLM_API_KEY 后启用语义分析）"
        return f"{self.model} @ {self.base_url}"

    def require(self) -> None:
        if not self.available:
            raise LLMError(
                "AI 报告模式需要 LLM：请在 .env 配置 LLM_API_KEY（或 DEEPSEEK_API_KEY），"
                "否则请显式设置 INTERVIEW_REPORT_MODE=rules 使用规则调试模式。"
            )

    def chat(self, system: str, user: str, json_mode: bool = False, timeout: int = 180) -> str:
        if not self.available:
            raise LLMError("LLM 未配置：请设置 LLM_API_KEY（或 DEEPSEEK_API_KEY）")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    f"{self.base_url}/chat/completions",
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {self.api_key}",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                usage = data.get("usage") if isinstance(data, dict) else None
                if isinstance(usage, dict):
                    self.usage["requests"] += 1
                    prompt = int(usage.get("prompt_tokens") or 0)
                    completion = int(usage.get("completion_tokens") or 0)
                    total = int(usage.get("total_tokens") or (prompt + completion))
                    self.usage["prompt_tokens"] += prompt
                    self.usage["completion_tokens"] += completion
                    self.usage["total_tokens"] += total
                return data["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                body = ""
                try:
                    body = exc.read().decode("utf-8", errors="ignore")[:500]
                except Exception:
                    pass
                last_exc = LLMError(f"HTTP {exc.code}: {body or exc.reason}")
                # 有些兼容端点不支持 response_format，去掉后重试一次
                if json_mode and "response_format" in payload:
                    payload.pop("response_format", None)
                    continue
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
        raise LLMError(f"LLM 调用失败: {last_exc}")

    def chat_json(self, system: str, user: str, timeout: int = 240) -> dict:
        text = self.chat(system, user, json_mode=True, timeout=timeout)
        obj = extract_json(text)
        if not isinstance(obj, dict):
            raise LLMError("LLM 没有返回合法 JSON")
        return obj
