# AGENTS.md

写给 coding agent 的工作说明。面向人的入口是 [README.md](README.md)，完整手册是 [docs/user-guide.md](docs/user-guide.md)。

## 先看什么

- 运行方式：`start.cmd`（唯一入口）→ `http://127.0.0.1:8765`
- 产品目标：面试录音 → 本地转写 → 人工确认 01/02 → LLM 生成 03–06 → 可重新生成/删除派生报告
- 技术栈：Python 3.12、FastAPI、服务端渲染 HTML/原生 JS（无前端构建步骤）、SQLite、faster-whisper
- 当前基线：`pytest -q` 为 79 passed（2026-12-17）

## 常用命令

```powershell
start.cmd
.\.venv\Scripts\python.exe scripts\download_model.py
.\.venv\Scripts\python.exe cli.py retranscribe --all   # 只转写，不调用 LLM
.\.venv\Scripts\python.exe cli.py correct --all        # LLM 术语校正，不生成 03–06
.\.venv\Scripts\python.exe cli.py reclean --all        # 不重转写，重排 01/02
.\.venv\Scripts\python.exe -m pytest -q
```

环境变量在 `.env.example`。默认 `report_mode=ai`，没有 `LLM_API_KEY` 时 AI 报告应明确失败，**不要静默退回规则版**。只有调试才显式设 `rules`。

## 代码地图

| 文件 | 职责 |
| --- | --- |
| `interview_agent/server.py` | FastAPI 路由、任务队列、页面拼装、媒体/文档下载 |
| `interview_agent/manage_ui.py` | 面试库、原始录音、报告、场次详情、文档页、编辑页的 HTML/CSS |
| `interview_agent/web_ui.py` | 首页录音台 HTML/CSS/JS |
| `interview_agent/ui_theme.py` | 各页共享的侧栏样式、按钮/状态样式、SPA 无刷新导航脚本 |
| `interview_agent/docmgr.py` | 编辑 01/02、重建 01/02、删除派生报告、从当前文本重生成 AI 报告 |
| `interview_agent/retranscribe.py` | 只转写、只校正、重排 01/02 |
| `interview_agent/transcribe.py` | faster-whisper 转写、设备选择、置信度 |
| `interview_agent/transcript.py` | 幻觉过滤、句子合并、规则清洗、LLM 词/句校正调用 |
| `interview_agent/analyze.py` | 问答配对、指标、AI 问题/复盘分析 |
| `interview_agent/reports.py` | 01–06 与跨场 Markdown 报告渲染 |
| `interview_agent/db.py`、`store.py` | SQLite 索引、会话文件与元数据 |
| `interview_agent/textutil.py`、`termfix.py`、`glossary.py` | 中文标点/空格、术语修正、词库候选 |
| `interview_agent/profile.py` | 长期背景记忆（岗位、技术栈、项目、禁改词）、从一段话/语音转写文本中 AI 抽取草稿，以及提示词上下文 |
| `tests/` | 单元测试与路由工作流测试 |

## 硬规则

1. **01/02 是源稿**：没有“删除 01/02”的接口；用户可以编辑。编辑 01 或 02 都会把同一段文本同步到另一份，并重建 01/02 的 Markdown；不会调用 LLM。
2. **重生成不重转写**：`regenerate_reports` 只读当前 01/02 + LLM，不调用 ASR；`retranscribe` 才重新 ASR。
3. **03–06 是派生报告**：删除只移到 `archive/trash_*`，不要删音频、01/02 或 `transcript.*.json`。
4. **文本变更后旧报告过期**：编辑/重排后要标记 `reports_stale`；不要自动替用户重跑 LLM。
5. **LLM 不接触音频**：只有文本（以及提示词）发送给 LLM。不要把音频传给云端。
6. **说话人/时间戳不能漂**：修复文本时保持 `transcript.corrected.json`、`transcript.normalized.json` 与会话的段数/顺序对应；不要重新洗牌。
7. **默认 `large-v3`**：不要把 Qwen 加回启动依赖；Qwen 0.6B/1.7B 已实测并移除，原因见 `docs/user-guide.md`。
8. **Python/Windows 路径**：用 `pathlib`；新增入口沿用 `start.cmd`，不要重新制造 `run.cmd`/`probe.cmd` 等一堆包装脚本。
9. **本地服务**：默认只绑 `127.0.0.1`；不要把服务暴露到公网。
10. **不要提交**：`data/`、`.env`、模型、`.venv*`、录音和报告原件（见 `.gitignore`）。

## 主要工作流

- 录音文件入库 → 会话/面试记录 → 转写 → 01/02 草稿
- 用户编辑/确认 01/02 → `docmgr.regenerate_reports` → 03–06
- 旧报告清理 → `delete_doc`（仅 03–06）
- 多面试：`/sessions` 搜索、`/docs` 分组、`/cross` 跨场分析

## 测试和验收

- 改后端/UI：先跑 `pytest -q`；至少覆盖路由返回、编辑保存、删除、状态更新。
- 改转写/校正：用真实短样本和 `correct --all`/`reclean --all` 验证 01/02 一致，检查 `transcript.filtered.json` 和 `transcript_stats` 不丢字段。
- 改 UI：至少 smoke：`/`、`/sessions`、`/recordings`、`/docs`、场次详情、文档页、编辑页返回 200；不要破坏现有表单 ID/API。
- 不要在测试里真的调用外部 LLM 或反复下载大模型；用 mock/临时数据目录。

## 容易踩的坑

- `reply`/`Request` 等 FastAPI 参数在 `from __future__ import annotations` 下要用模块级可解析的注解，避免退化成 query 参数导致 422。
- AI 模式默认缺 key 必须报错，测试里显式 `report_mode=rules` 才不会触发。
- 旧会话可能没有 `transcript.corrected.json` 或 `analysis.qa`；报告渲染要兼容逐段回退。
- 编辑提交必须校验段数，避免浏览器陈旧页面覆盖新内容。
- 报告文件标题和 H1 不应重复；CSS 的 `.md h1` 要隐藏报告内重复标题。

## 文档维护

README 只当入口/快速开始；操作细节放 `docs/`；Agent 的地图、硬规则和命令放本文件。改行为后同步这三处，不要让 README 膨胀回完整手册。
