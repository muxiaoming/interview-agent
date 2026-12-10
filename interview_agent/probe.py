"""录音探针：枚举设备、判定 A2DP/HFP、10 秒双轨试录、给出下一步建议。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import audio_devices as ad
from . import config


def run_probe(
    seconds: float = 10.0,
    device: str | int | None = None,
    mic_device: str | int | None = None,
    out_json: str | Path | None = None,
    threshold: float = ad.DEFAULT_RMS_THRESHOLD_DBFS,
) -> dict:
    devices = ad.list_devices()
    if not devices:
        raise RuntimeError("没有枚举到 WASAPI 设备")

    print("== 音频设备 ==")
    for d in devices:
        print("  " + ad.describe_device(d))

    system = ad.select_system_source(devices, device)
    try:
        mic = ad.select_mic(devices, mic_device)
    except RuntimeError as exc:
        print(f"[!] {exc}；将只测试对方轨")
        mic = None

    print("\n== 本次测试 ==")
    print(f"  对方轨（回环）: {ad.describe_device(system)}")
    print(f"  我的轨（麦克风）: {ad.describe_device(mic) if mic else '无'}")
    print(f"  时长: {seconds:.0f}s；请让会议/播放器出声并正常说话")
    result = ad.capture_dual(system, mic, seconds)

    evaluation = ad.evaluate_preflight(
        result["system"]["rms_dbfs"],
        result["mic"]["rms_dbfs"] if mic else -120.0,
        system.profile,
        mic_only=False,
        threshold=threshold,
    )

    advice: list[str] = []
    if mic is None:
        advice.append("没有找到可用麦克风：请检查 Windows 声音设置的输入设备。")
    if system.profile == "hfp":
        advice.append("当前是 HFP/免提端点：先按 docs/recording.md 禁用 HFP 播放/录音端点，只保留 A2DP；或先测进程回环。")
    if not result["system"]["ok"] or result["system"]["rms_dbfs"] < threshold:
        advice.append("对方轨没有有效电平：确认会议正在出声、音量未静音、选中了正确输出设备。")
    if mic is not None and (not result["mic"]["ok"] or result["mic"]["rms_dbfs"] < threshold):
        advice.append("麦克风没有有效电平：确认麦克风未被静音/未被其他程序独占。")
    if evaluation["passed"]:
        advice.append("该设备组合可用：可以直接用这个组合录音；建议再跑一次 10 秒确认稳定。")
    if not advice:
        advice.append("先按预检失败原因逐项排查；仍不行再考虑 A2DP-only 或虚拟声卡。")

    payload = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seconds": seconds,
        "threshold_dbfs": threshold,
        "devices": [d.to_dict() for d in devices],
        "selected": {
            "system": system.to_dict(),
            "mic": mic.to_dict() if mic else None,
        },
        "result": result,
        "evaluation": evaluation,
        "advice": advice,
    }

    print("\n== 结果 ==")
    for track, label in (("system", "对方"), ("mic", "我")):
        r = result[track]
        if r.get("ok"):
            print(f"  {label}: RMS {r['rms_dbfs']:.1f} dBFS，峰值 {r['peak_dbfs']:.1f} dBFS")
        else:
            print(f"  {label}: 未采集到（{r.get('error', '无输入')}）")
    for w in evaluation["warnings"]:
        print(f"  [警告] {w}")
    for reason in evaluation["reasons"]:
        print(f"  [失败] {reason}")
    for a in advice:
        print(f"  [建议] {a}")

    if out_json:
        p = Path(out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[ok] 探针结果: {p}")
    else:
        default_dir = config.data_dir() / "probe"
        default_dir.mkdir(parents=True, exist_ok=True)
        p = default_dir / f"probe-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[ok] 探针结果: {p}")

    return payload
