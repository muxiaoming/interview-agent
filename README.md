# 面试录音复盘

一个本地优先的面试录音与复盘工作台：
**Windows 双轨录音 → 本地转写 → 人工确认文本 → LLM 生成复盘报告。**

录音留在本机；LLM 只接收文本。01/02 可以改，03–06 可以从改后的文本重新生成，不需要重新转写。

> 这是给人看的入口页。要改代码，先读 [AGENTS.md](AGENTS.md)；完整操作手册在 [docs/user-guide.md](docs/user-guide.md)。

## 快速开始

环境：Windows 10/11、Python 3.12（没有时 `start.cmd` 会尝试安装）、约 10GB 磁盘；有 NVIDIA 显卡会快很多。

1. 双击 `start.cmd`，浏览器打开 `http://127.0.0.1:8765`。
2. 首页做一次“设备自检”，确认对方轨和自己的麦克风都有电平。
3. 要生成 03–06：复制 `.env.example` 为 `.env`，填 `LLM_API_KEY`。
4. 首次使用先下载本地转写模型：

   ```powershell
   .\.venv\Scripts\python.exe scripts\download_model.py
   ```

GPU 加速（可选）：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-gpu.txt
```

## 一次面试怎么用

1. **录音**：首页开始/停止；结束后可直接试听。
2. **转写**：只有旧报告、没有转写稿时，用 `cli.py retranscribe --all`；只转写，不调用 LLM。
3. **人工确认**：在场次详情编辑 01/02，改术语、错字、说话人，然后确认。01 是逐段校正稿，02 是合并后的问答实录；编辑任意一份，另一份同一段同步修改。
4. **生成复盘**：点“重新生成 AI 报告”。它只读当前 01/02，不重新转写。
5. **使用结果**：看 03–06；不需要的报告可删除（移到 `archive/trash_*`），01/02 不会被删。

## 页面

| 页面 | 用途 |
| --- | --- |
| `/` | 设备自检、双轨录音、最近录音试听 |
| `/sessions` | 面试库：状态、搜索、进入详情 |
| `/recordings` | 未入库的原始录音 |
| `/docs` | 按场次分组的 01–06 报告 |
| 场次详情 / 文档页 | 试听、改文本、确认、重新生成、删除派生报告 |

## 结构

```
录音 → 转写 → 01 逐段校正稿 / 02 问答实录
                      ↓ 人工确认
                  03–06 AI 报告 → 面试库 / 跨场分析
```

- **录音**：本机 WASAPI 双轨，系统声音 + 麦克风。
- **转写**：faster-whisper large-v3，默认走本机 GPU/CPU。
- **校正**：规则清洗 + 可选 LLM 术语/语义校正；人工编辑优先。
- **记忆与术语**：`/memory` 支持粘贴一段话或上传语音，由 AI 预填岗位背景、项目/技术栈和术语；核对后保存。语音先用本地 large-v3 转文字，再由 LLM 抽取字段，结果不会自动保存。
- **分析**：读确认后的 01/02 生成问题质量、提升项、表达分析和综合复盘。
- **存储**：音频/报告在文件里，索引在 SQLite（`data/interviews.db`）。

## 文档

- [docs/user-guide.md](docs/user-guide.md)：完整操作手册、配置、数据说明、Qwen 对比。
- [docs/recording.md](docs/recording.md)：录音设备、双轨、蓝牙和排障。
- [docs/interview-day.md](docs/interview-day.md)：面试当天检查清单。
- [AGENTS.md](AGENTS.md)：给编码 Agent 的命令、地图、硬规则和测试方式。

## 隐私与边界

- 音频不上传给 LLM；转写文本会在生成 AI 报告时发送给你配置的 LLM。
- 录音前必须取得对方同意，遵守当地法律和公司规定。
- 手机端通常不能内录腾讯会议；PC 双轨是主路径。
- 当前不包含 Qwen 大模型 ASR；实测和 1.7B 的显存问题留在操作手册里。

## 开发

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

最近基线：`79 passed`。仓库不提交 `data/`、`.env`、模型、虚拟环境和录音原件。
