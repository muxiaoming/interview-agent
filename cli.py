"""命令行入口。

  python cli.py record  --out data/raw/demo --consent --auto wemeetapp,TencentMeeting
  python cli.py probe   --seconds 10
  python cli.py verify  data/raw/demo
  python cli.py ingest  path/to/file.m4a --company 字节 --role 后端 --round 二面
  python cli.py ingest  path/to/phone.m4a --split   # 生成 audio/system|mic|mixed.wav
  python cli.py ingest  --system sys.wav --mic mic.wav --company ...
  python cli.py demo    [--runs 2]
  python cli.py cross
  python cli.py serve   [--port 8765]
  python cli.py list
  python cli.py doctor
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


def cmd_record(args) -> int:
    from interview_agent.recorder import record

    if not args.consent:
        print("[x] 需要 --consent：确认已告知面试官并符合当地录音法律。", file=sys.stderr)
        return 2
    out = args.out or str(ROOT / "data" / "raw" / datetime.now().strftime("%Y-%m-%d_%H%M"))
    try:
        record(
            out,
            mic_only=args.mic_only,
            auto=args.auto,
            max_hours=args.max_hours,
            stop_file=args.stop_file,
            device=args.device,
            mic_device=args.mic_device,
            preflight_seconds=0 if args.no_preflight else args.preflight_seconds,
            segment_minutes=args.segment_minutes,
            consent=True,
            allow_hfp=args.allow_hfp,
            no_sleep=args.no_sleep,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_probe(args) -> int:
    from interview_agent.probe import run_probe

    try:
        run_probe(
            seconds=args.seconds,
            device=args.device,
            mic_device=args.mic_device,
            out_json=args.out,
            threshold=args.threshold,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[x] {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_verify(args) -> int:
    from interview_agent.recorder import verify

    try:
        result = verify(args.prefix)
    except Exception as exc:  # noqa: BLE001
        print(f"[x] 校验失败: {exc}", file=sys.stderr)
        return 1
    return 0 if result.get("passed") else 1


def cmd_ingest(args) -> int:
    from interview_agent.pipeline import ingest

    if not args.path and not args.system:
        print("[x] 需要文件路径，或 --system/--mic 双轨", file=sys.stderr)
        return 2
    sess = ingest(
        path=args.path,
        system_track=args.system,
        mic_track=args.mic,
        company=args.company,
        role=args.role,
        round_=args.round,
        data_dir=args.data_dir,
        use_llm=not args.no_llm,
        session_id=args.session_id,
        model_size=args.model,
        split_audio=args.split,
    )
    _print_done(sess)
    return 0


def cmd_demo(args) -> int:
    from interview_agent.pipeline import ingest

    sample = ROOT / "sample" / "transcript_sample.json"
    if not sample.exists():
        print(f"[x] 示例不存在: {sample}", file=sys.stderr)
        return 2
    for i in range(max(1, args.runs)):
        sess = ingest(
            path=sample,
            company=args.company if i == 0 else args.company + "-复现",
            role=args.role,
            round_=args.round,
            data_dir=args.data_dir,
            use_llm=not args.no_llm,
        )
        _print_done(sess)
    return 0


def cmd_retranscribe(args) -> int:
    from interview_agent.retranscribe import retranscribe_session
    from interview_agent.store import list_sessions

    sids = list(args.sessions or [])
    if args.all:
        sids = [s.id for s in list_sessions(args.data_dir)]
    if not sids:
        print("[x] 需要会话 ID，或用 --all", file=sys.stderr)
        return 2
    failed = 0
    for sid in sids:
        try:
            print(f"[..] {sid}: 重新转写（不调用大模型）…", flush=True)
            result = retranscribe_session(args.data_dir, sid, model_size=args.model, archive=not args.no_archive)
            print(
                f"[ok] {sid}: {result['segments']} 段，{result['duration_sec']} 秒，"
                f"术语替换 {result['term_replacements']}，模型 {result['model']}，LLM={result['llm_used']}",
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"[x] {sid}: {exc}", file=sys.stderr)
    return 1 if failed else 0


def cmd_reclean(args) -> int:
    from interview_agent.retranscribe import reclean_session
    from interview_agent.store import list_sessions

    sids = list(args.sessions or [])
    if args.all:
        sids = [s.id for s in list_sessions(args.data_dir)]
    if not sids:
        print("[x] 需要会话 ID，或用 --all", file=sys.stderr)
        return 2
    failed = 0
    for sid in sids:
        try:
            result = reclean_session(args.data_dir, sid)
            print(
                f"[ok] {sid}: {result['segments']} 段，本次剔幻觉 {result['removed']}，"
                f"累计 {result['filtered_total']}，术语替换 {result['term_replacements']}，LLM={result['llm_used']}",
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"[x] {sid}: {exc}", file=sys.stderr)
    return 1 if failed else 0


def cmd_correct(args) -> int:
    from interview_agent.retranscribe import correct_session
    from interview_agent.store import list_sessions

    sids = list(args.sessions or [])
    if args.all:
        sids = [s.id for s in list_sessions(args.data_dir)]
    if not sids:
        print("[x] 需要会话 ID，或用 --all", file=sys.stderr)
        return 2
    failed = 0
    for sid in sids:
        try:
            print(f"[..] {sid}: AI 术语校正（不生成复盘）…", flush=True)
            result = correct_session(args.data_dir, sid, force=bool(getattr(args, "force", False)))
            print(
                f"[ok] {sid}: {result['segments']} 段，术语替换 {result['term_replacements']}，"
                f"AI 改动 {result['llm_changed']} 段 / {result['llm_batches']} 批，LLM={result['llm_used']}",
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"[x] {sid}: {exc}", file=sys.stderr)
    return 1 if failed else 0


def cmd_cross(args) -> int:
    from interview_agent.cross import run_cross

    cross, path = run_cross(args.data_dir, use_llm=not args.no_llm)
    print(f"[ok] 跨场分析: {path}")
    print(f"     场次 {cross.get('session_count')}，问题 {cross.get('question_count')}，LLM={cross.get('llm_used')}")
    return 0


def cmd_list(args) -> int:
    from interview_agent.store import list_sessions

    rows = list_sessions(args.data_dir)
    if not rows:
        print("（还没有会话）")
        return 0
    print(f"{'会话 ID':<44} {'状态':<8} {'公司/岗位':<24} 创建时间")
    print("-" * 100)
    for s in rows:
        st = s.status.get("stage", "?")
        label = f"{s.meta.get('company', '')}/{s.meta.get('role', '')}".strip("/")
        print(f"{s.id:<44} {st:<8} {label[:24]:<24} {s.meta.get('created_at', '')[:19]}")
    return 0


def cmd_serve(args) -> int:
    try:
        from interview_agent.server import main

        main(host=args.host, port=args.port, data_dir=args.data_dir, open_browser=args.open)
    except ModuleNotFoundError as exc:
        print(f"[x] 启动失败: {exc}", file=sys.stderr)
        print("    安装 Web 依赖: pip install fastapi uvicorn python-multipart", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"[x] 启动失败: {exc}", file=sys.stderr)
        return 2
    return 0


def cmd_doctor(args) -> int:
    import importlib
    import os

    print("== 环境检查 ==")
    print(f"python: {sys.version.split()[0]}")
    print(f"项目目录: {ROOT}")
    checks = [
        ("pyaudiowpatch", "录音（WASAPI 回环）"),
        ("faster_whisper", "音频转写"),
        ("fastapi", "手机上传 Web"),
        ("uvicorn", "Web 服务"),
        ("parselmouth", "声学特征（可选）"),
        ("mcp", "MCP 控制面（可选）"),
    ]
    for mod, desc in checks:
        try:
            importlib.import_module(mod)
            print(f"[ok] {mod:<16} {desc}")
        except Exception:
            print(f"[--] {mod:<16} {desc}（未安装）")
    key = os.environ.get("LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
    print(f"[{'ok' if key else '--'}] LLM_API_KEY   {'已配置' if key else '未配置（AI 报告模式启动分析时会报错）'}")
    print(f"数据目录: {Path(args.data_dir or ROOT / 'data').resolve()}")
    return 0


def _print_done(sess) -> None:
    print(f"[ok] 会话: {sess.id}")
    print(f"     目录: {sess.dir}")
    print("     报告:")
    for p in sorted(sess.dir.glob("0*.md")):
        print(f"       - {p.name}")
    audio = sess.dir / "audio"
    if audio.exists():
        print("     音频:")
        for p in sorted(audio.glob("*.wav")):
            print(f"       - audio/{p.name}")


def main() -> int:
    ap = argparse.ArgumentParser(description="面试录音复盘 Agent")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("record", help="Windows 双轨录音")
    p.add_argument("--out", default="")
    p.add_argument("--mic-only", action="store_true")
    p.add_argument("--auto", default="", help="检测到该进程就等待/录音，退出后停止，如 wemeetapp,TencentMeeting")
    p.add_argument("--max-hours", type=float, default=3.0)
    p.add_argument("--stop-file", default=None)
    p.add_argument("--device", default=None, help="输出设备名/index；默认用默认输出的回环")
    p.add_argument("--mic-device", default=None, help="麦克风名/index；默认用默认输入")
    p.add_argument("--preflight-seconds", type=float, default=10.0)
    p.add_argument("--no-preflight", action="store_true")
    p.add_argument("--segment-minutes", type=float, default=10.0)
    p.add_argument("--consent", action="store_true", help="确认已告知同意/符合当地法律")
    p.add_argument("--allow-hfp", action="store_true")
    p.add_argument("--no-sleep", action="store_true")
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("probe", help="录音探针：设备/Profile/10 秒双轨电平")
    p.add_argument("--seconds", type=float, default=10.0)
    p.add_argument("--device", default=None)
    p.add_argument("--mic-device", default=None)
    p.add_argument("--out", default=None, help="probe.json 路径")
    p.add_argument("--threshold", type=float, default=-50.0)
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("verify", help="校验录音双轨时长/静音")
    p.add_argument("prefix", help="录音输出前缀，不带扩展名")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("ingest", help="导入音频/视频/转写文件并分析")
    p.add_argument("path", nargs="?")
    p.add_argument("--system", default=None, help="双轨：对方声音（WASAPI system.wav）")
    p.add_argument("--mic", default=None, help="双轨：我的声音（mic.wav）")
    p.add_argument("--company", default="")
    p.add_argument("--role", default="")
    p.add_argument("--round", default="")
    p.add_argument("--session-id", default=None, help="复用已创建的会话目录（内部/异步用）")
    p.add_argument("--data-dir", default=None)
    p.add_argument("--model", default=None, help="faster-whisper 模型：tiny/base/small/medium/large-v3（默认 large-v3，可用环境变量 INTERVIEW_ASR_MODEL 覆盖）")
    p.add_argument("--split", action="store_true", help="单轨手机录音：按说话人时间段生成 audio/system|mic|mixed.wav")
    p.add_argument("--no-llm", action="store_true")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("retranscribe", help="仅重新转写并规则整理，不调用大模型")
    p.add_argument("sessions", nargs="*", help="会话 ID；不传则需 --all")
    p.add_argument("--all", action="store_true")
    p.add_argument("--force", action="store_true", help="已有 AI 报告也重新校正 01/02（不重转写）")
    p.add_argument("--model", default=None)
    p.add_argument("--data-dir", default=None)
    p.add_argument("--no-archive", action="store_true")
    p.set_defaults(func=cmd_retranscribe)

    p = sub.add_parser("reclean", help="不重新转写也不调大模型：过滤已知幻觉并用最新词典重排 01/02")
    p.add_argument("sessions", nargs="*", help="会话 ID；不传则需 --all")
    p.add_argument("--all", action="store_true")
    p.add_argument("--data-dir", default=None)
    p.set_defaults(func=cmd_reclean)

    p = sub.add_parser("correct", help="只调用 LLM 两轮校正 01/02 的术语和明显 ASR 错字，不生成 AI 复盘")
    p.add_argument("sessions", nargs="*", help="会话 ID；不传则需 --all")
    p.add_argument("--all", action="store_true")
    p.add_argument("--data-dir", default=None)
    p.set_defaults(func=cmd_correct)

    p = sub.add_parser("demo", help="用内置示例跑通全流程（无需音频/LLM）")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--company", default="示例公司")
    p.add_argument("--role", default="后端开发")
    p.add_argument("--round", default="二面")
    p.add_argument("--data-dir", default=None)
    p.add_argument("--no-llm", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("cross", help="跨场共性分析")
    p.add_argument("--data-dir", default=None)
    p.add_argument("--no-llm", action="store_true")
    p.set_defaults(func=cmd_cross)

    p = sub.add_parser("list", help="列出会话")
    p.add_argument("--data-dir", default=None)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("serve", help="启动本地 Web 控制台")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--data-dir", default=None)
    p.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("doctor", help="检查依赖")
    p.add_argument("--data-dir", default=None)
    p.set_defaults(func=cmd_doctor)

    args = ap.parse_args()
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
