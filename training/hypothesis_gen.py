#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hypothesis_gen.py — 创造性假设发现（2026-11-29 ZCode · GitHub 清单第 3 件续）

出处：Aether-liusiqi/cell-mem 的 "creative hypothesis discovery"——
夜间巩固不只提炼教训，还能从跨记忆的模式中发现规律并生成假设。
night_consolidate ⑥ 做"矛盾/关联/强化"，本模块补"假设发现"。

方法：从巩固队列抽取关键词 → 跨日期聚类 → 3+ 行共享同一主题时生成假设。
假设不是结论——标记为"待验证"，次日晚间复查后升格或废弃。

用法：
  python -I hypothesis_gen.py               # 从巩固队列生成假设
  python -I hypothesis_gen.py --min-cluster 3  # 最小聚类阈值
  python -I hypothesis_gen.py --json
产出：consolidation_hypotheses.md（追加式，每条假设有"提出日期/依据行数/状态:待验证"）
退出码：0 正常（含"无新假设"）；2 队列缺失。
"""
import io
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

QUEUE = Path(__file__).parent / "consolidation_queue.md"
HYPOTHESES = Path(__file__).parent / "consolidation_hypotheses.md"

# 停用词：太泛不构成主题
STOP = {"的", "了", "在", "是", "和", "与", "或", "但", "不", "都", "也", "要", "会", "被",
        "修复", "修复=", "已修", "commit", "git", "test", "检查", "验证", "测试"}

STOP_RE = re.compile(
    r"(主人令|开始进行|不要拖|已推送|push|commit|git |语法 OK|自检|RESULT|PASS|FAIL)", re.I)


def extract_themes(lines):
    """从队列行提取关键词主题（2-4 字中文词 + 英文词），过滤停用词。"""
    themes = defaultdict(list)  # theme → [(date, line_snippet)]
    for date, author, text in lines:
        words = re.findall(r"[\u4e00-\u9fff]{2,4}|[a-z_]{3,}", text.lower())
        seen_in_line = set()
        for w in words:
            if w in STOP or w in seen_in_line:
                continue
            seen_in_line.add(w)
            themes[w].append((date, author, text[:80]))
    return themes


def find_patterns(themes, min_cluster=3):
    """找跨日期聚簇的主题：同一主题出现在 ≥min_cluster 个不同日期。"""
    patterns = []
    for theme, entries in sorted(themes.items(), key=lambda x: -len(x[1])):
        dates = sorted(set(d for d, _, _ in entries))
        if len(dates) < min_cluster:
            continue
        authors = sorted(set(a for _, a, _ in entries))
        patterns.append({
            "theme": theme,
            "count": len(entries),
            "dates": dates,
            "authors": authors,
            "samples": [t for _, _, t in entries[:3]],
        })
    return patterns


def gen_hypothesis(pattern):
    """从模式生成假设（模板化——确定性，不用 LLM）。"""
    theme = pattern["theme"]
    n = pattern["count"]
    spans = len(pattern["dates"])
    authors = "/".join(pattern["authors"])
    return (f"跨 {spans} 天出现 {n} 条与「{theme}」相关的记录（{authors}）——"
            f"假设：{theme} 是一个跨项目/跨时间的系统性模式，"
            f"值得提炼为手法卡或规则；验证方式=次日晚间复查是否有新实例。")


def load_existing_hypotheses():
    """读已有假设的主题（避免重复生成）。"""
    if not HYPOTHESES.exists():
        return set()
    themes = set()
    for m in re.finditer(r"主题[：:]\s*[「]([^」]+)[」]", HYPOTHESES.read_text(encoding="utf-8")):
        themes.add(m.group(1))
    return themes


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="创造性假设发现")
    ap.add_argument("--min-cluster", type=int, default=3, help="最小跨日期聚簇阈值")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if not QUEUE.exists():
        print(f"队列不存在: {QUEUE}")
        return 2
    lines = []
    for raw in io.open(QUEUE, encoding="utf-8"):
        s = raw.rstrip()
        m = re.match(r"^-\s+\[([^\]]+)\]\s+\[([^\]]+)\]\s*(.*)$", s)
        if m:
            lines.append((m.group(1), m.group(2), m.group(3)))
    if not lines:
        print("队列为空")
        return 0

    themes = extract_themes(lines)
    patterns = find_patterns(themes, args.min_cluster)
    existing = load_existing_hypotheses()
    new_patterns = [p for p in patterns if p["theme"] not in existing]

    if as_json := ("--json" in sys.argv):
        print(json.dumps({"patterns": patterns, "new": new_patterns}, ensure_ascii=False, indent=1))
        return 0

    print(f"主题扫描: {len(themes)} 个主题, {len(patterns)} 个跨日期模式, {len(new_patterns)} 个新假设")
    if not new_patterns:
        print("（无新假设——所有跨日期模式已登记）")
        return 0

    # 追加到假设文件
    now = time.strftime("%Y-%m-%d %H:%M")
    entry = f"\n## 假设发现 {now}（{len(new_patterns)} 条新假设）\n"
    for p in new_patterns:
        hyp = gen_hypothesis(p)
        entry += f"\n- **主题「{p['theme']}」** ({p['count']} 条/{len(p['dates'])} 天/{'/'.join(p['authors'])})\n"
        entry += f"  - 假设：{hyp}\n"
        entry += f"  - 状态：待验证（次日晚间复查）\n"
        for sample in p["samples"][:2]:
            entry += f"  - 依据：{sample[:80]}\n"
    with io.open(HYPOTHESES, "a", encoding="utf-8") as f:
        f.write(entry)
    print(f"已追加到 {HYPOTHESES.name}")
    for p in new_patterns:
        print(f"  新假设: 主题「{p['theme']}」 {p['count']} 条/{len(p['dates'])} 天")
    return 0


if __name__ == "__main__":
    sys.exit(main())
