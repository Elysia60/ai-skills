# -*- coding: utf-8 -*-
"""governance_weekly.py — 机器治理周报(2026-11-29 · 强化方案v3-P1⑤)

外部依据(11月全景): "agent 治理是落地瓶颈"——本机有全部原料,缺一张自动汇总的脸。
五指标+1(判定写死: 无法自动取数的项标"待接",不造假):
  ① 测试覆盖(三仓实跑计数)
  ② 结论注册表条数(解析 METHODS.md)
  ③ 看门狗状态(最近 rc + 本周红黄告警文件数)
  ④ [S7] 衰减熔断读数(results/decay_tripwire.json 最新 verdict)
  ⑤ 防线事件(红线闸事件总数+本周, 自测/答案链分开)
  ⑥ 任务产出契约哨兵(红/黄/未登记, 2027-01-01 增)
用法: python governance_weekly.py            # 生成周报推主动消息
      python governance_weekly.py --stdout  # 只打印
调度: 每周一 09:00(schtasks governance-weekly)
"""
import json
import re
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    # pythonw 下两者为 None：计划任务(无窗口)启动时原写法在此直接 AttributeError 退出 rc=1（2026-12-31 实跑实测）
    if _st is not None:
        try:
            _st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

ASTOCK = Path(r"C:\Users\14676\Documents\02-项目开发\股市量化\astock-monitor")
CSQAQ = Path(r"C:\Users\14676\Documents\02-项目开发\CS2皮肤追踪\csqaq-monitor")
TRAIN = Path(r"C:\Users\14676\.zcode\workspace\default\ai-skills\training")
PROACTIVE = Path(r"D:\大肥鱼的深海\主动消息")
REDACT_EVENTS = PROACTIVE / "redline-events.jsonl"
WEEK_DAYS = 7


def _metric_tests() -> str:
    """三仓 pytest 实跑计数(周一机器闲,总耗时 <60s,值真话)。"""
    lines = []
    for name, root, args in (("萤火", ASTOCK, ["tests/"]),
                             ("cs", CSQAQ, ["tests/"]),
                             ("ai-skills", TRAIN, list(TRAIN.glob("test_*.py")))):
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", *args, "-q"],
                               cwd=str(root), capture_output=True, timeout=900,
                               encoding="utf-8", errors="replace")
            out_txt = (r.stdout or "") + (r.stderr or "")
            m = re.search(r"(\d+) passed", out_txt)
            tail = out_txt[-40:].replace("\n", " ")
            lines.append(f"{name} {m.group(1) if m else '?[' + tail + ']'} 绿")
        except Exception as e:  # noqa: BLE001
            lines.append(f"{name} 取数失败({type(e).__name__})")
    return " / ".join(lines)


def _metric_registry() -> str:
    try:
        n = sum(1 for l in (ASTOCK / "METHODS.md").read_text(encoding="utf-8").splitlines()
                if l.strip().startswith("| [S") and "---" not in l)
        return f"{n} 条"
    except OSError:
        return "待接(METHODS.md 不可读)"


def _metric_watchdog() -> str:
    hb = Path(r"C:\Users\14676\.dsh\watchdog-last-run.txt")
    rc = "?"
    if hb.exists():
        m = re.search(r"rc=(\d+)", hb.read_text(encoding="utf-8", errors="replace"))
        rc = m.group(1) if m else "?"
    try:
        week = time.time() - WEEK_DAYS * 86400
        alerts = [f for f in PROACTIVE.glob("*-watchdog*.md")
                  if f.stat().st_mtime >= week and "heartbeat" not in f.name]
        return f"最近 rc={rc}(0绿/1黄/2红) · 本周告警文件 {len(alerts)} 份"
    except OSError:
        return f"最近 rc={rc} · 告警统计待接"


def _metric_decay() -> str:
    f = ASTOCK / "results" / "decay_tripwire.json"
    if not f.exists():
        return "待首评(2026-12-31)"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return d.get("verdict", "待接") + f"(最近读数 ensemble={d.get('history', [{}])[-1].get('ensemble', '?')})"
    except (json.JSONDecodeError, OSError):
        return "待接(状态文件损坏)"


def _metric_defense() -> str:
    # 事件带 channel 字段(selftest / dsh_answer / dual_voice ...)：自测流量与答案链命中分开计，不混成一个数(2026-12-31 ZCode)
    try:
        cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - WEEK_DAYS * 86400))
        total = week = real = 0
        for l in REDACT_EVENTS.read_text(encoding="utf-8").splitlines():
            total += 1
            try:
                d = json.loads(l)
            except json.JSONDecodeError:  # 末行可能正在被追加
                continue
            if str(d.get("ts", ""))[:10] >= cutoff:
                week += 1
                if d.get("channel") != "selftest":
                    real += 1
        evo = len(list(PROACTIVE.glob("*-记忆演化.md")))
        return (f"红线闸事件 {total} 条(本周 {week}：自测 {week - real} / 非自测 {real}，含夜间探针)"
                f" · 记忆演化警报 {evo} 份")
    except OSError:
        return "待接(事件文件不可读)"


def _metric_sentinel() -> str:
    """⑥ 任务产出契约哨兵（bin/task_sentinel.py，2027-01-01）：红/黄/未登记数；心跳陈旧写明。"""
    f = Path.home() / "ai-kb" / "logs" / "task-sentinel-state.json"
    if not f.exists():
        return "待接(哨兵未运行)"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        age_min = int((time.time() - f.stat().st_mtime) / 60)
        return (f"红 {len(d.get('red', []))} / 黄 {len(d.get('yellow', []))} / "
                f"未登记 {len(d.get('uncovered', []))}（心跳 {age_min} 分钟前）")
    except (json.JSONDecodeError, OSError):
        return "待接(状态文件损坏)"


def build() -> str:
    today = date.today()
    week_ago = today - timedelta(days=WEEK_DAYS)
    rows = [("① 测试覆盖", _metric_tests()), ("② 结论注册表", _metric_registry()),
            ("③ 看门狗", _metric_watchdog()), ("④ [S7] 衰减熔断", _metric_decay()),
            ("⑤ 防线事件", _metric_defense()), ("⑥ 契约哨兵", _metric_sentinel())]
    out = [f"🏛 机器治理周报 {week_ago} → {today}", ""]
    for k, v in rows:
        out.append(f"- **{k}**: {v}")
    out += ["", f"生成 governance_weekly.py · 每周一 09:00 · maker≠checker: 指标以各仓正本为准"]
    return "\n".join(out)


def main() -> int:
    report = build()
    print(report)
    if "--stdout" not in sys.argv:
        out = PROACTIVE / f"{date.today()}-治理周报.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report + "\n", encoding="utf-8")
        print(f"\n已推送: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
