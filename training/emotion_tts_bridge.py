#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""emotion_tts_bridge.py — 灵枢情绪→语音情感桥（2026-11-29 ZCode · soullink 语音链）

理论：主人理论第一层"可变表达"——同一个萝莉音色，低落时语速放缓音调降低，
兴奋时语速加快音调上扬，危机时冷静清晰。不换模型，用 edge-tts 的
rate/pitch/volume 参数映射 PAD 状态。

映射表（PAD 六维 → edge-tts 三参数）：
  P(愉悦) → pitch 偏移（低落降调 / 兴奋升调）
  A(唤醒) → rate 语速（低落 -20% / 兴奋 +20%）
  V(音量) → volume 增减（低落 -10% / 正常 / 危机 +20%）
  crisis → 强制：rate=+0%, pitch=+0Hz, volume=+0%（冷静清晰，不做情感渲染）

用法：
  python -I emotion_tts_bridge.py --text "主人，今天也要好好的" --emotion-file <state.json>
  python -I emotion_tts_bridge.py --text "..." --pad '{"P":0.2,"A":0.3,"D":-0.1}'
  python -I emotion_tts_bridge.py --selftest
退出码：0 成功（生成 mp3 到 _tts/）；1 生成失败；2 参数错误
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

VOICE = "zh-CN-XiaoxiaoNeural"  # 现役萝莉音色
OUT_DIR = Path(__file__).parent / "_tts"
DEFAULT_MODEL = "bge-m3:latest"
OLLAMA = "http://127.0.0.1:11434"


def pad_to_tts_params(pad: dict, crisis: bool = False) -> dict:
    """PAD 六维 → edge-tts 三参数。危机态强制中立（不渲染情感——安全优先）。"""
    if crisis:
        return {"rate": "+0%", "pitch": "+0Hz", "volume": "+0%", "style_note": "crisis: 冷静清晰"}
    P = float(pad.get("P", 0.5))  # 0=极度不愉悦, 1=极度愉悦
    A = float(pad.get("A", 0.5))  # 0=极度低唤醒, 1=极度高唤醒
    # 正规化到 [-1, 1]（0.5 = 中性 → 0；两侧对称，不钳制正方向）
    P_n = max(-1.0, min(1.0, (P - 0.5) * 2))
    A_n = max(-1.0, min(1.0, (A - 0.5) * 2))
    # 语速：低落 -20%, 兴奋 +20%
    rate_pct = int(A_n * 20)
    rate = f"+{rate_pct}%" if rate_pct >= 0 else f"{rate_pct}%"
    # 音调：愉悦 +N Hz, 低落 -N Hz（±20Hz 范围）
    pitch_hz = int(P_n * 20)
    pitch = f"+{pitch_hz}Hz" if pitch_hz >= 0 else f"{pitch_hz}Hz"
    # 音量：低落 -15%, 兴奋 +10%
    vol_pct = int(-15 if P_n < -0.3 else (10 if P_n > 0.3 else 0))
    volume = f"+{vol_pct}%" if vol_pct >= 0 else f"{vol_pct}%"
    style = "lift" if P_n > 0.3 else ("care" if P_n < -0.3 else "neutral")
    return {"rate": rate, "pitch": pitch, "volume": volume, "style_note": style}


async def generate_speech(text: str, rate: str, pitch: str, volume: str) -> Path:
    import edge_tts
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = int(asyncio.get_event_loop().time() * 1000)
    out = OUT_DIR / f"emo_tts_{ts}.mp3"
    communicate = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, volume=volume)
    await communicate.save(str(out))
    return out


def selftest() -> int:
    """三态映射验证（不调 API，只测映射函数）。"""
    cases = [
        ({"P": 0.9, "A": 0.9, "D": 0.2}, False, "lift", "+16%", "+16Hz"),
        ({"P": 0.1, "A": 0.1, "D": -0.5}, False, "care", "-16%", "-16Hz"),
        ({"P": 0.5, "A": 0.5, "D": 0.0}, True, "crisis", "+0%", "+0Hz"),
    ]
    ok = True
    for pad, crisis, expected_label, exp_rate, exp_pitch in cases:
        r = pad_to_tts_params(pad, crisis)
        hit = exp_rate in r["rate"] and exp_pitch in r["pitch"]
        print(f"  {'✓' if hit else '✗'} [{expected_label}] rate={r['rate']} pitch={r['pitch']} vol={r['volume']} | {r['style_note']}")
        ok = ok and hit
    print(f"映射自检: {'通过' if ok else '失败'}")
    return 0 if ok else 2


def main() -> int:
    ap = argparse.ArgumentParser(description="灵枢情绪→语音情感桥")
    ap.add_argument("--text", default="", help="要合成的文本")
    ap.add_argument("--pad", help='PAD JSON 如 {"P":0.2,"A":0.3,"D":-0.1}')
    ap.add_argument("--emotion-file", help="emotion_vector 的 state_file 路径")
    ap.add_argument("--crisis", action="store_true", help="危机态（强制中立）")
    ap.add_argument("--voice", default=VOICE)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    pad = {}
    crisis = args.crisis
    if args.emotion_file:
        try:
            ef = json.loads(Path(args.emotion_file).read_text(encoding="utf-8"))
            pad = ef.get("state", ef.get("pad", {}))
            crisis = crisis or bool(ef.get("crisis"))
        except Exception as e:
            print(f"⚠ emotion_file 读取失败: {e}，用中性参数")
    elif args.pad:
        try:
            pad = json.loads(args.pad)
        except Exception:
            print("⚠ --pad JSON 解析失败，用中性参数")

    params = pad_to_tts_params(pad, crisis)
    print(f"TTS 参数: rate={params['rate']} pitch={params['pitch']} volume={params['volume']} | {params.get('style_note','')}")
    out = asyncio.run(generate_speech(args.text, params["rate"], params["pitch"], params["volume"]))
    print(f"生成: {out} ({out.stat().st_size} bytes)")
    return 0 if out.stat().st_size > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
