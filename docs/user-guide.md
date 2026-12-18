# 面试录音复盘

一个只在本地运行的面试录音与复盘工具：Windows 电脑负责双轨录音、本地转写和 AI 分析，手机只负责录下来后把文件传回电脑。

目标不是“会议转写器”，而是把一场面试整理成能执行的复盘材料：

- **01 原始转录**：逐段校正稿，保留时间戳和说话人；ASR 原稿留在 `transcript.raw.json`。
- **02 问答实录**：把同一说话人的连续发言合并成完整问答，清理语气词，人工可改。
- **03 问题与回答质量 / 04 提升清单 / 05 表达与状态分析 / 06 综合复盘**：由 AI 基于确认后的文本生成。
- **跨场共性分析**：汇总多场面试反复出现的问题和短板。

> 录音、转写和报告默认都在本机。只有 03–06 的 AI 分析会把文本发送给你配置的 LLM；音频不会发给 LLM。

## 快速开始

### 1. 启动

双击项目根目录的 `start.cmd`。首次启动会自动：

1. 找 Python 3.12 / uv；都没有时安装 Python 3.12（优先 winget，失败后用 python.org 安装包）；
2. 创建 `.venv` 并安装依赖；
3. 启动 `http://127.0.0.1:8765` 并打开浏览器。

第一次使用建议先下载本地转写模型（约 3.1GB）：

```powershell
.\.venv\Scripts\python.exe scripts\download_model.py
```

默认模型是 **faster-whisper large-v3**。有 NVIDIA 显卡时安装 GPU 依赖；不装会自动使用 CPU（慢但能跑）：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-gpu.txt
```

如果安装依赖或模型下载受网络影响，检查代理后重试。环境变量 `INTERVIEW_ASR_MODEL`、`INTERVIEW_ASR_DEVICE` 可以覆盖默认模型和设备。

### 2. 配置 AI（生成 03–06 前必须）

复制 `.env.example` 为 `.env`，填写 LLM 接口信息。当前默认是 **AI 报告模式**：没有配置会直接报错，不会悄悄生成规则版报告。

```powershell
Copy-Item .env.example .env
```

至少需要：

```ini
LLM_API_KEY=...
```

模型名、接口地址等按你使用的服务填写。03–06 和跨场分析都依赖 LLM；01/02、编辑和重新转写不调用 LLM。

## 使用流程

### 录音

首页 `/` 只做录音和临时试听：

- 先点“设备自检”，确认对方轨（系统声音）和自己的麦克风都有电平；
- 勾选已获得同意的录音提示；
- 开始录音，面试结束后停止；
- 停止后最近一条会自动出现，可以直接播放。

### 转写 → 人工确认 → AI 复盘

这是推荐流程，避免把没确认的转写直接交给模型浪费钱：

1. 在 `/sessions` 打开一场面试，或先用已有录音文件入库；
2. 如果只有旧报告，运行“只重新转写”：

   ```powershell
   .\.venv\Scripts\python.exe cli.py retranscribe --all
   ```

   它只重转写并生成 01/02，不调用 LLM；
3. 进入 01 或 02，点“编辑文本”，逐段改错字、补术语、调整说话人；
4. 点“确认 01/02 文本”；
5. 点“重新生成 AI 报告”。它只读当前 01/02，**不会重新转写**；
6. 在报告页查看 03–06；不喜欢的报告可以删除，删除会移到 `archive/trash_*`，不会动音频和 01/02。

命令行等价入口：

```powershell
.\.venv\Scripts\python.exe cli.py retranscribe --all   # 只转写，不调用 LLM
.\.venv\Scripts\python.exe cli.py correct --all        # 只做两轮术语/错字校正，不生成复盘
.\.venv\Scripts\python.exe cli.py reclean --all        # 不重转写：过滤已知幻觉 + 新词典重排 01/02
```

### 页面

| 页面 | 用途 |
| --- | --- |
| `/` 工作台 | 设备自检、双轨录音、最近录音试听 |
| `/sessions` 面试库 | 所有面试场次、状态、录音和文档数、公司/岗位/轮次搜索 |
| `/recordings` 原始录音 | 未入库的原始文件；可“入库并打开” |
| `/docs` 报告 | 按场次分组的 01–06 报告入口 |
| 场次详情 | 音频、基本信息、自评、确认文本、重新转写/分析、文档列表 |
| 文档页 | 渲染后的 Markdown、编辑 01/02、重新生成 AI 报告、删除 03–06、下载 HTML/Markdown |
| 编辑页 | 逐段改文本和说话人；保存后重建 01/02，并把旧 AI 报告标记为过期 |

删除只对 03–06 开放；01/02 是源稿，不允许删除，只能编辑或重新转写。每次重新生成前请确认 01/02 已经人工改过；AI 不是“不会出错”的保证。

## 文档和数据结构

每场面试在 `data/sessions/<会话ID>/`：

| 文件 | 说明 |
| --- | --- |
| `01_原始转录.md` | 逐段校正稿；由 `transcript.corrected.json` 渲染，原始 ASR 在 `transcript.raw.json` |
| `02_归一化转录.md` | 问答体：同一说话人的连续片段合并；由规则清洗 + 可选 AI 校正 |
| `03_问题与回答质量.md` | 逐题问答、分类、风险和改进建议 |
| `04_提升清单.md` | 优先级排序的改进动作 |
| `05_表达与状态分析.md` | 语速、停顿、口癖等行为信号（不是心理诊断） |
| `06_综合复盘.md` | 综合评分卡和训练计划 |
| `transcript.raw.json` | ASR 原稿（不显示在报告页，用于追溯） |
| `transcript.corrected.json` | 01 的结构化源 |
| `transcript.normalized.json` | 02 的结构化源 |
| `analysis.json` / `metrics.json` | AI 分析结果和指标 |
| `archive/` | 重新转写前旧报告、删除的派生报告（`trash_*`） |

`data/interviews.db` 保存面试、录音、问题、提升项等索引；`data/glossary.json` 保存术语修正候选。词库不是“全部自动采信”：人工确认/高置信词条才会用于后续校正。

### 记忆与术语

打开 `/memory` 可以维护两类长期资料：

- **AI 提取**：粘贴一段自我介绍/简历片段，或上传一段语音；语音先由本地 **large-v3** 转成文字，再由 LLM 抽取出岗位方向、技术栈、项目和术语。结果只预填表单，不会自动保存；核对后再点“保存背景”。`large-v3` 做的是语音转文字（ASR），把一段话拆成结构化字段的是后面的 LLM；
- **面试背景**：目标岗位方向、技术栈、项目/业务关键词、常用正确术语、不要仅凭词形硬改的词。每场面试的公司/岗位/轮次会自动带入；
- **术语审核**：AI 校正产生的新候选默认是“待确认”，不会进入后续提示词。人工启用后才会用于校正；也可以禁用或删除。

背景只用于判断术语和语境，不会让 AI 补造经历。AI 校正时，所有请求会按会话保存在 `correction_cache.json`，同一段文本重复校正不会重复调用模型；`AI 修改总览` 会显示 API 批次、缓存命中和 token 用量。

`01` 是逐段校正稿，不是对话体；连续发言被合并成完整问答的是 `02`。编辑 01 会同步同一段文本到 02，编辑 02 也会同步回 01；两份 Markdown 都会重建，不会调用 LLM。改完任意一份都会把旧 AI 报告标记为过期，需要重新生成。

## AI 转写方案与本机实测

当前使用 **faster-whisper large-v3**，在 RTX 2060 6GB 上可以跑；`ctranslate2` 的 int8_float16 比直接跑 LLM 解码路径省显存。大模型 ASR（Qwen3-ASR）曾在本机测过，现已不安装、不随项目分发。

同一条 90 秒系统声音样本的实测（RTX 2060 6GB，2026-12）：

| 方案 | 耗时 | 显存 | 结果 |
| --- | --- | --- | --- |
| Qwen3-ASR-0.6B | 约 24 秒（加载约 6 秒） | 约 2.1GB，峰值约 2.7GB | 中文口语不错，但样本里术语/句子错误更多，时好时坏 |
| faster-whisper large-v3 | 约 20 秒 | 6GB 内 | 本样本错误更少，当前采用 |
| Qwen3-ASR-1.7B | 未在 6GB 上跑 | 全精度约 4GB 权重，需 8–12GB 才比较稳 | 6GB 容易 OOM；没有继续采用 |

为什么去掉 Qwen：

- 0.6B 在这个样本没有稳定优于 large-v3，额外依赖和下载成本不划算；
- 1.7B 在 6GB 显存上不现实；批量建议 16GB 以上；
- 不再保留 `.venv-qwen`、`models/Qwen3-ASR-0.6B`、`scripts/qwen_ab.py`，避免占硬盘和误调用。

如果以后换 8GB 以上显卡，可以再单独做 A/B；不要把 Qwen 作为当前启动依赖。

## 配置

`.env.example` 是配置清单，常见项：

- `LLM_API_KEY`、模型名、接口地址；
- `INTERVIEW_REPORT_MODE`：默认 `ai`；只有本地调试时才显式设 `rules`；
- `INTERVIEW_ASR_MODEL`：默认 `large-v3`；也可以改 `small` 等；
- `INTERVIEW_ASR_DEVICE`：自动检测，或指定 `cuda` / `cpu`；
- `ASR_COMPUTE`：默认 int8/float16 自动。

## 隐私与合规

- 音频、01/02 和报告在本机文件系统；
- 03–06、术语校正提示词会发送给配置的 LLM；不要把未脱敏的音频/文本发给不可信服务；
- 面试录音前必须告知并取得对方同意，遵守当地法律和公司政策；本工具不能替代合规判断；
- 不要把"录音文件的默认存放位置"当隐私保护；`data/`、`.env`、模型和虚拟环境不要提交到 Git。

## 已知限制

- 手机端系统通常不允许普通 App 内录腾讯会议；PC 双轨/系统声音是主路径。
- 蓝牙耳机可能切到 HFP 通话模式，导致音质下降或系统声音不可用；录音前先做设备自检。
- 转写仍会产生同音字、术语和幻觉；01/02 需要人工确认，02 的问答合并也不能保证 100% 正确。
- LLM 分析依赖提示词和模型，不是客观评分；结论要自己复核。
- 首次安装 Python/依赖/模型需要网络和磁盘；Windows 双击入口是 `start.cmd`。

## 开发与测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

当前测试覆盖录音、导入、会话/报告、文档编辑与删除、网页路由、记忆/术语审核和 LLM 校正缓存。最近一次结果：`79 passed`。

主要文件：

- `interview_agent/server.py`：FastAPI 本地控制台与任务队列；
- `interview_agent/manage_ui.py`：面试库、报告、文档和编辑页面；
- `interview_agent/docmgr.py`：01/02 编辑、重建 01/02、删除派生报告、重新生成 AI 报告；
- `interview_agent/transcribe.py`、`retranscribe.py`、`transcript.py`：转写、重转写和术语校正；
- `interview_agent/analyze.py`、`reports.py`、`markdown_view.py`：AI 分析、报告和 Markdown 渲染；
- `interview_agent/web_ui.py`：首页录音台；
- `start.cmd`：唯一启动入口。

仓库只放代码和脱敏示例，不提交 `data/`、`.venv/`、`.venv-qwen/`、`models/`、`.env`、录音和报告原件。
