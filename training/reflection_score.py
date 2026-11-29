#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reflection_score.py — 巩固队列重要性评分（2026-11-29 ZCode · GitHub 清单第 3 件）

出处：generative_agents（joonspk-research，22.4k★）的 reflection 三件套中的
importance/poignancy 评分思想——但不用 LLM 打分（零成本、确定性、可审计），
改用规则信号加权。定位：night_consolidate ⑥ 已做"矛盾/关联/强化"（A-MEM 蒸馏），
本模块补的是它没有的第三件——**蒸馏优先级**（SKILL #42"攒 50+ 再蒸馏"时先蒸谁）。

评分信号（0-10 封顶，规则透明可审计）：
  +4  红线/危关/安全（绝对优先——蓝图红线条款相关）
  +2  根因/修复/防回归/修法（可复用工程知识）
  +1.5  仪器/测试/验收/checker/maker（验证体系）
  +1.5  裁决/认账/认领/台账（治理事件）
  +1  数值证据（测试数/提交号/端口/毫秒——可复核性）
  -1  过短（<40 字，信息密度低）
  -2  重复（作者+首 30 字与前文重复——同夜多会话同报一件事）
输出：按 importance 降序的报告 + consolidation_scores.json（旁路文件，不改队列本体）。

用法：
  python -I reflection_score.py            # 评分并打印 TOP 10
  python -I reflection_score.py --top 20   # 前 20
  python -I reflection_score.py --json     # 机器可读
退出码：0 正常；2 队列文件缺失。
"""
import io
import json
import re
import sys
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

QUEUE = Path(__file__).parent / "consolidation_queue.md"
OUT = Path(__file__).parent / "consolidation_scores.json"

LINE_RE = re.compile(r"^-\s+\[([^\]]+)\]\s+\[([^\]]+)\]\s*(.*)$")

SIGNALS = [
    (re.compile(r"红线|危关|危机|自杀|热线|安全边界", re.I), 4.0, "红线/安全"),
    (re.compile(r"根因|修复|防回归|修法|修复=|bugfix|crash", re.I), 2.0, "修复知识"),
    (re.compile(r"仪器|测试|验收|checker|maker|复演|复验|基准", re.I), 1.5, "验证体系"),
    (re.compile(r"裁决|认账|认领|台账|裁定|驳回|反核", re.I), 1.5, "治理"),
    (re.compile(r"\d+测全绿|\d+/\d+|commit|[0-9a-f]{7,}|端口 \d+|rc=\d", re.I), 1.0, "数值证据"),
]
DUP_WINDOW = 30  # 重复判定：作者 + 前 30 字


def score_line(text: str, seen_keys: set) -> tuple:
    score = 5.0  # 基线
    hits = []
    for pat, w, name in SIGNALS:
        if pat.search(text):
            score += w
            hits.append(name)
    if len(text) < 40:
        score -= 1.0
        hits.append("过短")
    key = None
    m = LINE_RE.match(text) or re.match(r"^\[([^\]]+)\]\s+\[([^\]]+)\]\s*(.*)$", text)
    if m:
        key = (m.group(2)[:20], m.group(3)[:30])
    if key and key in seen_keys:
        score -= 2.0
        hits.append("重复")
    if key:
        seen_keys.add(key)
    return max(1.0, min(10.0, round(score, 1))), hits


def main() -> int:
    if not QUEUE.exists():
        print(f"队列不存在: {QUEUE}")
        return 2
    top_n = 10
    if "--top" in sys.argv:
        top_n = int(sys.argv[sys.argv.index("--top") + 1])
    as_json = "--json" in sys.argv
    seen = set()
    rows = []
    for raw in io.open(QUEUE, encoding="utf-8"):
        s = raw.rstrip()
        if not s.startswith("- "):
            continue
        imp, hits = score_line(s[2:], seen)
        rows.append({"importance": imp, "signals": hits, "line": s[:200]})
    rows.sort(key=lambda r: -r["importance"])
    payload = {"total": len(rows), "avg": round(sum(r["importance"] for r in rows) / len(rows), 2) if rows else 0,
               "top": rows[:top_n], "all": rows}
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
    else:
        print(f"== 巩固队列重要性评分：{len(rows)} 行，均值 {payload['avg']} ==")
        for r in rows[:top_n]:
            print(f"  [{r['importance']:>4}] {'/'.join(r['signals']) or '基线'} ｜ {r['line'][:110]}")
        print(f"（TOP {min(top_n, len(rows))} / 全量 {len(rows)}；蒸馏时按此优先；明细 {OUT.name}）")
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
