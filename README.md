# 面试录音复盘 Agent

把一场面试的录音变成一套可执行的复盘材料：**原始转录、归一化转录、逐题质量、提升清单、表达与状态分析、综合复盘、跨场共性**。

手机只负责“选文件上传”，Windows 负责转写、分析和归档；腾讯会议/网页会议在 PC 上时，可以直接双轨录音。

---

## 0. 双击 start.cmd（唯一入口）

**第一次**（约 5–15 分钟，取决于网络）：

1. **不需要手动装 Python**：直接双击项目根目录的 **`start.cmd`**；
   - 系统已有 Python 3.12 或 uv 时直接使用；
   - 都没有时，`start.cmd` 会自动安装 Python 3.12（优先 winget，失败则从 python.org 下载 per-user 安装包）；
2. 它会自动创建 `.venv`、安装依赖、启动本地网页并打开浏览器；
3. 网页里按顺序点：
   - **1. 设备自检（10 秒）**：让如流/会议出声并说话，确认对方和麦克风都有电平；
   - 勾选“已告知并同意录音”；
   - **2. 开始录音**：面试开始前点，录音会一直进行；
   - **停止录音**：面试结束点；
   - **试听**：停止后“最近录音”第一条会自动展开，直接播放/下载；其他录音点开也能试听；
   - **校验**：确认双轨有时长、有声音；
   - **分析**：到 `/sessions` 打开这场面试，在详情页点“转写并分析”。主页只负责录音，不再放分析按钮。

> 录音窗口（命令行窗口）不要关，关掉就停止本地服务。
> 默认会打开 `http://127.0.0.1:8765`；默认只监听本机，手机不能直接访问。需要手机上传时看第 4 节。
> 只有一个入口：`start.cmd`。旧版 `probe.cmd` / `record.cmd` / `verify.cmd` / `run.cmd` 已移除；需要命令行时看第 5 节。

**换另一台 Windows 电脑（GitHub 下载/克隆后）**：
双击 `start.cmd` 即可；首次会联网装依赖。
默认转写模型是 `large-v3`（约 3.1 GB）。推荐先下载到项目内，避免 Hugging Face 直连卡住：

```powershell
\.venv\Scripts\python.exe scripts\download_model.py
```

下载完成后会放到 `data/models/faster-whisper-large-v3/`，程序会自动优先使用它。
有 NVIDIA GPU 时再装可选依赖（不装会自动用 CPU，慢但能跑）：

```powershell
\.venv\Scripts\python.exe -m pip install -r requirements-gpu.txt
```

程序会自动检测 CUDA/cuBLAS/cuDNN；检测失败时回退 CPU，不需要改配置。环境变量 `INTERVIEW_ASR_MODEL` / `INTERVIEW_ASR_DEVICE` 可覆盖默认值（例如 `small`、`cpu`）。
不要上传 `.venv/`、`data/`、`.hf-cache2/`、`.uv-cache/`；这些已在 `.gitignore` 里。
不要把网页单独放到 GitHub Pages：录音需要本机 Python 访问 Windows 音频设备，必须在这台电脑上跑 `start.cmd`。

> 如果自动安装 Python 失败，通常是网络/代理或公司策略拦截；按窗口提示手动安装 Python 3.12（勾选 **Add python.exe to PATH**）再双击。
> 如果安装依赖失败，检查网络/代理；uv 缓存权限问题可用 `set UV_CACHE_DIR=%CD%\.uv-cache`。

## 0.1 录音库与报告管理

启动后除了 `/` 录音页，还有三个管理入口：

- **`/sessions` 录音库**：每场面试一行，显示公司/岗位/轮次、状态、录音文件数和报告数；点进去可以试听分轨、改名、看报告、点“转写并分析”。
- **`/recordings` 原始录音**：列出 `data/raw/` 里所有录音，包括还没生成面试会话的文件。
- **`/docs` 报告**：按面试场次分组，标题显示公司/岗位/轮次/时间；点开后是网页内渲染的可视化报告，不再直接打开 `.md` 原文。

### 先转写、人工确认、再调用 AI

如果担心转写术语不准、AI 分析白花钱，可以先只跑本地转写和规则整理，不调用大模型：

```powershell
.\.venv\Scripts\python.exe cli.py retranscribe --all
```

每场会归档旧的 01–06 报告，用 large-v3 重新转写，只生成 `01_原始转录.md` 和 `02_归一化转录.md`（问答实录），术语表自动修正 PgSQL、Agent、ES、JS、MinerU 等常见误转，状态变为“待确认转写”。打开这场面试的 02，确认文字没问题后点“确认转写稿”，再点“生成 AI 复盘”；未确认时分析接口会拒绝调用大模型。旧报告在会话的 `archive/before_retranscribe_*` 里，确认不要后可删。

结构化索引在 `data/interviews.db`（六张表：interviews、recordings、questions、findings、actions、memories）；原始音频、转写全文和报告仍留在文件里，数据库只保存路径和查询字段。

已有原始录音首次入库：

```powershell
.\.venv\Scripts\python.exe scripts\import_real.py
```

当前两场真实面试的验收口径：`2 interviews / 22 recordings`（18 个原始分轨 + 4 个派生 full），无孤儿、无重复路径。

---

## 1. 输出文件

每场面试一个目录：`data/sessions/<会话ID>/`

| 你想要的文件 | 实际产物 | 说明 |
| --- | --- | --- |
| 原始转录 | `01_原始转录.md` + `transcript.raw.json` | ASR 原样保留，可追溯 |
| 问答实录（去口癖/口误） | `02_归一化转录.md` | 同一说话人连续发言合并为完整问答，只展示有效问答；规则清洗 + AI 校正 |
| 面试官爱问什么、哪些没答好、要加强什么 | `03_问题与回答质量.md`、`04_提升清单.md` | 逐题评分、问题分类、改进建议、优先级 |
| 多场面试的共性提升点 | `data/cross/跨场共性分析.md` | 高频问题、反复短板、流利度趋势、训练计划 |
| 附加 | `05_表达与状态分析.md`、`06_综合复盘.md` | 流利度/紧张信号/评分卡/7 天计划 |

同时保留：`analysis.json`、`metrics.json`、`status.json`、`source/`。

分析维度不是只看“答得对不对”：

- **内容**：是否偏题、遗漏点、结构、量化结果、追问风险；
- **表达**：语速、口癖密度、停顿占比、开口延迟、重复/自我更正；
- **状态**：紧张信号（口癖、长停顿、语速波动、音高/音量波动），明确标注“行为信号，不是心理诊断”；
- **跨场**：同类问题出现频率、反复短板、流利度趋势。

---

## 2. 30 秒跑通（不需要音频）

默认是 **AI 报告模式**：必须先配置 `LLM_API_KEY`。没有 key 会直接报错，不会悄悄生成规则版报告。

```powershell
python cli.py demo --runs 2
python cli.py cross --no-llm
```

会生成两场示例会话和跨场报告。打开 `data/sessions/<id>/03_问题与回答质量.md` 看效果。

> 仓库里 `data/demo/` 是一份已经跑好的示例，可以直接打开看。

只做本地调试时才显式切到规则版：

```powershell
$env:INTERVIEW_REPORT_MODE = "rules"
python cli.py demo --runs 2
python cli.py cross --no-llm
```

---

## 3. 安装

核心流水线**只用标准库**，不装依赖也能跑 demo。

按需安装：

```powershell
python -m pip install -r requirements.txt
```

| 依赖 | 用途 | 不装的影响 |
| --- | --- | --- |
| `faster-whisper` | 音频/视频转写 | 只能导入 JSON/文本转写 |
| `pyaudiowpatch` | Windows 双轨录音 | 不能用 `cli.py record` |
| `fastapi` `uvicorn` `python-multipart` | 手机上传 Web | 不能用 `cli.py serve` |
| `parselmouth` | 音高/音量波动 | 紧张信号少两个声学指标 |
| `mcp` | MCP 控制面 | 不能用 `mcp_server` |

---

## 4. 手机上传（可选）

双击 `start.cmd` 后，页面下方就是“手机文件上传”。但 `start.cmd` 默认只监听 `127.0.0.1`，手机打不开；临时需要手机上传时，在项目目录改用：

```powershell
.\.venv\Scripts\python.exe cli.py serve --host 0.0.0.0 --port 8765
```

手机和电脑连同一 Wi-Fi，浏览器打开 `http://<电脑局域网IP>:8765`，选录音/视频/JSON，填公司/岗位/轮次，上传。后续会补上 LAN 开关和访问 token。

- 上传后后台自动跑：转写 → 归一化 → 指标 → 分析 → 报告；
- 页面 4 秒自动刷新，完成后列出 6 份报告；在网页内渲染，原始 `.md` 只供下载；
- 本地服务没有登录鉴权，**不要暴露到公网**；只在可信 Wi-Fi 使用；
- 文件很大时上传会慢，但分析在后台线程，不会卡页面。

如果不想用页面：

```powershell
python cli.py ingest "D:\Downloads\面试录音.m4a" --company 某公司 --role 后端 --round 二面
```

---

## 5. Windows 录音怎么选

| 方式 | 要装什么 | 双轨 | 适合 | 备注 |
| --- | --- | --- | --- | --- |
| **本仓库 CLI** | `pyaudiowpatch` | ✅ | 腾讯会议 PC / 浏览器会议 | WASAPI 回环 + 麦克风，无 GUI |
| 腾讯会议 PC 本地录制 | 无（需权限） | 单文件 | 主持人/有录制权限 | 最稳，会提示对方 |
| Xbox Game Bar | 无 | 视频 | 应急 | `Win+G`，事后 ffmpeg 抽音频 |
| 立体声混音 + ffmpeg | 无（声卡支持） | 需双流 | 零代码 | 声卡要暴露 Stereo Mix |
| OBS | OBS | ✅ | 要录画面/多源 | 重，但成熟 |
| 浏览器 Tab Capture | 无 | 单轨 | 网页会议 | `getDisplayMedia({audio:true})` |

### 5.1 双轨录音（网页控制台）

双击 **`start.cmd`**，浏览器打开后：

1. 点 **1. 设备自检（10 秒）**，让会议/播放器出声并正常说话；
2. 勾选“已告知并同意录音”；
3. 点 **2. 开始录音**；
4. 面试结束点 **停止录音**；
5. 在“最近录音”里点 **校验**。

控制台默认用 Windows 默认输出回环 + 默认麦克风，不需要填设备名。高级用法/蓝牙排查见 [docs/recording.md](docs/recording.md)。

命令行等价操作：

```powershell
# 1) 先跑 10 秒探针：让会议/播放器出声并说话
python cli.py probe --seconds 10

# 2) 探针通过后正式录（--consent 必填）
python cli.py record --out data/raw/2026-12-09_1430_某公司 --consent `
  --device "Headphones" --mic-device "Microphone" --segment-minutes 10

# 3) 录完校验双轨时长/静音
python cli.py verify data/raw/2026-12-09_1430_某公司
```

- `*.system.000.wav` = 对方（WASAPI 回环）；`*.mic.000.wav` = 你；
- 每 10 分钟切一段，崩溃少丢；
- 开录前强制 10 秒预检，HFP 端点直接拒绝，不会产生“看起来成功”的静音文件；
- 加 `--auto` 会先等会议进程出现，再预检/录音；正式面试前建议先 `probe`，不想等预检就加 `--no-preflight`，录完 `verify`；
- 检测到会议进程自动开始/停止，也可以 `Ctrl+C` 或创建 `<out>.stop`；
- **蓝牙耳机**：先探针；HFP/免提端点不可靠，按 `docs/recording.md` 转 A2DP-only / 进程回环 / 虚拟声卡；
- **没有 `--consent` 不录**：确认已告知面试官并符合当地法律。

停止后导入：

```powershell
python cli.py ingest --system data/raw/xxx.system.000.wav --mic data/raw/xxx.mic.000.wav --company 某公司 --role 后端 --round 二面
```

有多个分段时，先把同一轨的 `*.000.wav`、`*.001.wav` 按顺序拼起来（或直接分别转写），再导入。

### 5.2 只有手机录音

手机端方案（系统“应用通话录音”、屏幕录制 + 外放等）见上一轮讨论。拿到文件后：

```powershell
python cli.py ingest "D:\path\phone.m4a" --company 某公司 --role 后端
```

单轨录音没有可靠的说话人标签时，程序会用“疑问句=面试官、其余交替”的启发式；**准确率有限**，报告里会提示。能双轨就双轨。

如果希望手机录音也生成类似电脑端的三份音频，加 `--split`：

```powershell
python cli.py ingest "D:\path\phone.m4a" --split --company 某公司 --role 后端
```

输出在会话目录：

```text
audio\system.wav   面试官时间段（其余静音）
audio\mic.wav      我说话的时间段（其余静音）
audio\mixed.wav    原音频解码，用于对照试听
speakers.json      时间段、说话人、重叠区间
```

这是**按时间段门控**，不是盲源分离：两人同时说话的区间会同时保留在 system/mic 里，不是严格纯音轨；分析仍以原转录和 `speaker` 标签为准。

### 5.3 网页链接面试

大厂常用的网页面试（腾讯会议网页版、牛客、赛码、自研页面）本质都是浏览器在放 WebRTC 音频：

- PC 上用 `cli.py record` 同样能抓回环；
- 如果页面只有你说话（单向录屏面试），用 `--mic-only`；
- 不想装依赖：Chrome 控制台 `getDisplayMedia({video:true,audio:true})` 选标签页 + 分享音频，`MediaRecorder` 录 webm。

---

## 6. 配置 LLM（AI 报告必选）

默认 `INTERVIEW_REPORT_MODE=ai`：转写校正、逐题复盘和跨场分析都必须调用 LLM；没有 key 会在开始转写前直接失败，不再自动回退规则版。

复制 `.env.example` 为 `.env`：

```ini
LLM_API_KEY=sk-...
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

也支持任何 OpenAI 兼容端点（通义、Kimi、Ollama 的 `/v1` 等）。程序启动时自动读 `.env`，不覆盖已有环境变量。

配置项：

```ini
# 默认 ai：必须 AI；rules 仅供调试
INTERVIEW_REPORT_MODE=ai

# 转写后的 AI 校正：修正同音字、技术术语、专有名词；默认开启
INTERVIEW_AI_CORRECTION=1

# 领域词表，逗号分隔；只提示模型，不做硬替换
INTERVIEW_GLOSSARY=ReAct,Plan,Agent,Tool Call,RAG
```

大模型校正会保留原始转写（`01_原始转录.md`），修正后的文本写入 `02_归一化转录.md`；不会改时间戳或说话人。ReAct、Plan 是 Agent 的模式名，提示词会明确要求不要改成 React/Vue。

规则版仅用于离线调试：

```powershell
$env:INTERVIEW_REPORT_MODE = "rules"
python cli.py ingest ... --no-llm
```

---

## 7. MCP 控制面

MCP 不是录音技术，只是让 Agent 在对话里控制录音/分析。采集仍然走 WASAPI。

```powershell
python -m interview_agent.mcp_server
```

在 DSH 的 MCP 配置里加一个 stdio server（路径按你的实际目录改）：

```json
{
  "mcpServers": {
    "interview-agent": {
      "command": "python",
      "args": ["-m", "interview_agent.mcp_server"],
      "cwd": "D:\\Dev\\IDE\\DeepSeek Harness\\Workspace\\test\\interview-agent",
      "env": { "LLM_API_KEY": "sk-..." }
    }
  }
}
```

工具：

- `start_recording(label, auto, consent, device, mic_device)`：**必须 consent=true**，否则拒绝
- `stop_recording()` / `recording_status()`
- `ingest_file(path, company, role, round, use_llm)`：**异步**启动，立即返回会话 ID
- `session_status(session_id)`：查转写/分析进度
- `list_sessions()` / `cross_analysis()` / `get_report(session_id, file_name)`

注意：MCP 工具是同步调用，`start_recording` 立即返回，不要让它阻塞一小时；转写/分析用后台进程或 CLI。

---

## 8. 目录结构

```
interview-agent/
  cli.py                     # 入口：record/ingest/demo/cross/serve/list/doctor
  interview_agent/
    recorder.py              # WASAPI 回环 + 麦克风，双轨 WAV
    transcribe.py            # faster-whisper（可选）
    transcript.py            # 读取/说话人/归一化/双轨合并
    metrics.py               # 语速、口癖、停顿、流利度、紧张信号、声学
    analyze.py               # 问答配对、分类、规则评分、LLM 增强、跨场聚合
    reports.py               # 6 份 Markdown + 跨场报告
    pipeline.py              # 流水线编排
    server.py                # 本地 Web 控制台 + 手机上传（FastAPI）
    mcp_server.py            # MCP 控制面（可选）
    store.py / config.py / textutil.py / llm.py
  sample/transcript_sample.json  # 合成样例，不是真实面试
  tests/test_pipeline.py
  data/
    sessions/<id>/           # 每场产物
    cross/                   # 跨场共性
    raw/                     # 录音原始文件
```

---

## 9. 评分口径（避免“黑箱分数”）

- **流利度**：语速 25% + 口癖 25% + 停顿 20% + 重复/更正 15% + 开口速度 15%，0–100；
- **紧张信号**：口癖密度、长停顿、开口延迟、自我更正、模糊限定词、语速波动；有音频再加 F0/强度波动。**是行为信号，不是心理诊断**；
- **内容质量**：规则版看结构词、量化、长度、是否“不知道”、口癖；LLM 版会补遗漏点、回答提纲、追问风险；
- **跨场**：问题按字符 bigram 相似度聚类，统计出现场次与平均质量。

单场分数噪声大，建议看多场趋势。

---

## 10. 已知限制

- 单轨手机录音的说话人分离是启发式，问答配对可能出错；双轨最稳；
- 规则版对“答得对不对”的判断是粗粒度的，真正的语义质量靠 LLM；
- 停顿按转写分段的间隔估算，ASR 把长句合并时会低估停顿；
- 默认中文转写用 `large-v3` + 自动 GPU；`small` 更快但错字多，可用 `--model small` 或 `INTERVIEW_ASR_MODEL=small` 强制切换；
- 双轨转写会自动删除 mic 里串入的面试官原话（与 system 文本相似且时间重叠），避免同一问题被当成本人的回答；
- 转写启用词级时间戳，长段的开始/结束时间以实际词边界为准；
- **录音探针/预检/分段已实现，并在目标 Windows 上跑过真实双轨录音；但 DSH 沙箱本身不能访问音频设备，换电脑后仍需先在网页点“设备自检”**；
- 进程回环（T1）暂未封装，先用 OBS 做 10 秒验证；通过后再做 v0.2 helper；
- 声学特征需要 `parselmouth`，且只对“我”的语音段提取；
- Web 控制台已用 FastAPI TestClient 做冒烟测试（页面/状态/权限边界），但真实录音仍需在目标 Windows 上点一次“开始/停止/校验”；
- 录音必须在目标 Windows 机器上用真实蓝牙耳机跑 `设备自检` + 30 分钟会议验证；
- 录音前请确认知情同意与当地法律要求。

---

## 11. 测试

```powershell
python -m unittest discover -s tests -v
```

覆盖：完整流水线产物、口癖清洗、文本转写解析、LLM 归一化 + 语义增强（FakeLLM）、A2DP/HFP 判定、双轨预检、分段 WAV、录音校验、假音频端到端录音、Web 控制台页面/权限。
