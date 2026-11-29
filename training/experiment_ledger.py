#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""experiment_ledger.py — 试验台账（2026-11-29 ZCode · AFML Ch.11 / SR 11-7 轻量版）

理论出处：López de Prado AFML Ch.11 "A backtest is not an experiment"——
回测是对多次试验的测量而非假设检验；不记录试验次数 = PBO/DSR 无法校正 = 回测结果不可信。
SR 11-7 模型风险三支柱之"持续监控"的个人版前置。

功能：
  1. log_experiment(name, config_hash, result, notes) — 每次调参/回测/筛选记一条
  2. trial_count(name) — 该实验名累计试验次数（DSR 公式输入）
  3. summary() — 全台账摘要（试验数排名 / 最近 N 条 / PBO 就绪判定）
存储：experiment_ledger.jsonl（每行一条 JSON，追加式）

用法：
  python -I experiment_ledger.py log --name "csqaq_rule1_v3" --result "sharpe=1.2,win=58%" --notes "参数窗口[3,7]"
  python -I experiment_ledger.py count --name "csqaq_rule1_v3"
  python -I experiment_ledger.py summary
退出码：0 正常；2 无台账。
"""
import io
import json
import sys
import time
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

LEDGER = Path(__file__).parent / "experiment_ledger.jsonl"


def log_experiment(name, config_hash, result, notes=""):
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "name": name,
           "config_hash": config_hash, "result": result, "notes": notes[:200]}
    with io.open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"已登记: [{name}] 第 {trial_count(name)} 次 | result={result}")


def trial_count(name):
    if not LEDGER.exists():
        return 0
    return sum(1 for line in io.open(LEDGER, encoding="utf-8")
               if json.loads(line).get("name") == name)


def summary():
    if not LEDGER.exists():
        print("台账为空")
        return
    entries = [json.loads(l) for l in io.open(LEDGER, encoding="utf-8") if l.strip()]
    by_name = {}
    for e in entries:
        by_name.setdefault(e["name"], []).append(e)
    print(f"== 试验台账：{len(entries)} 条 / {len(by_name)} 个实验 ==")
    for name, es in sorted(by_name.items(), key=lambda x: -len(x[1])):
        dsr_ready = "✓ PBO/DSR 就绪" if len(es) >= 10 else f"⚠ {len(es)}/10 次（不足 PBO 最低样本）"
        print(f"  {name}: {len(es)} 次 | {dsr_ready}")
        print(f"    最近: {es[-1]['ts']} result={es[-1]['result'][:60]}")
    total = sum(len(es) for es in by_name.values())
    print(f"\nPBO/DSR 就绪判定：{'✓ 至少一个实验 ≥10 次' if any(len(es) >= 10 for es in by_name.values()) else '⚠ 所有实验 <10 次——PBO/DSR 需 ≥10 个独立试验'}")


def main() -> int:
    argv = sys.argv
    if len(argv) < 2 or argv[1] == "summary":
        summary()
        return 0
    cmd = argv[1]
    if cmd == "log":
        name = argv[argv.index("--name") + 1] if "--name" in argv else "unnamed"
        result = argv[argv.index("--result") + 1] if "--result" in argv else ""
        notes = argv[argv.index("--notes") + 1] if "--notes" in argv else ""
        config_hash = argv[argv.index("--hash") + 1] if "--hash" in argv else ""
        log_experiment(name, config_hash, result, notes)
        return 0
    if cmd == "count":
        name = argv[argv.index("--name") + 1] if "--name" in argv else ""
        print(trial_count(name))
        return 0
    print("用法: experiment_ledger.py log|count|summary [--name N] [--result R] [--notes N] [--hash H]")
    return 1


if __name__ == "__main__":
    sys.exit(main())
