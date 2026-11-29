#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data_quality_check.py — 行级数据质量检查器 + 坏行反例 fixture（2026-11-29 ZCode）

出处：GitHub 补全清单（企业级第 3 缺——数据质量门禁）。快手/GX 教训：
校验规则自身必须用已知坏数据测试，否则就是摆设（GX 漏 400 行、Pandera 漏 200 行）。

六类坏行（fixture）：
  1. null_date: date 为 None/空
  2. future_date: date > 今天
  3. extreme_ret: |fwd_ret| > 50%（统计不可能的收益）
  4. duplicate: (date, verdict) 重复
  5. negative_score: score < 0
  6. missing_verdict: verdict 为空字符串
每类一个已知坏行生成器 + 检查器逐类抓出的断言——规则本身用坏数据验证。

用法：
  python -I data_quality_check.py --rows file.jsonl     # 检查数据文件
  python -I data_quality_check.py --selftest            # 六类坏行自检
退出码：0 干净；1 有违规；2 自检失败。
"""
import io
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TODAY = datetime.now().strftime("%Y-%m-%d")
MAX_RET = 0.50  # 统计不可能的收益阈值
MIN_DATE = "2014-01-01"


def check_rows(rows):
    """行级检查，返回 [(idx, rule, detail)]。rows = dict 列表（须含 date, features）。"""
    violations = []
    seen_pairs = set()
    for i, row in enumerate(rows):
        date = row.get("date")
        feats = row.get("features", {})
        # 1. date 为空或缺失
        if not date or not isinstance(date, str):
            violations.append((i, "null_date", f"date={date}"))
            continue
        # 2. 未来日期
        if date > TODAY:
            violations.append((i, "future_date", f"date={date} > today={TODAY}"))
        # 3. 过早日期
        if date < MIN_DATE:
            violations.append((i, "early_date", f"date={date} < {MIN_DATE}"))
        # 4. ret 越界
        ret = row.get("fwd_ret") or row.get("fwd14_net") or 0
        if abs(ret) > MAX_RET:
            violations.append((i, "extreme_ret", f"|ret|={abs(ret):.4f} > {MAX_RET}"))
        # 5. score 负值
        score = feats.get("score")
        if score is not None and score < 0:
            violations.append((i, "negative_score", f"score={score}"))
        # 6. verdict/bucket 为空（分别检查——`or` 链会把空串短路成 None 导致漏检）
        for fld in ("verdict", "bucket"):
            val = feats.get(fld)
            if val is not None and not str(val).strip():
                violations.append((i, "missing_verdict", f"{fld} 为空串"))
                break
        # 7. duplicate (date, verdict)
        verdict = feats.get("verdict") or feats.get("bucket") or ""
        pair = (date, verdict)
        if pair in seen_pairs:
            violations.append((i, "duplicate", f"(date,verdict)=({date},{verdict}) 重复"))
        seen_pairs.add(pair)
    return violations


def _bad_rows():
    """生成 6 类已知坏行（fixture）。"""
    today_plus = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
    return [
        {"source": "test", "date": None, "features": {"score": 50}, "label": "涨"},                    # 1 null_date
        {"source": "test", "date": today_plus, "features": {"score": 50}, "label": "涨"},             # 2 future_date
        {"source": "test", "date": "2026-01-01", "features": {"score": 50}, "label": "涨", "fwd_ret": 0.65},  # 3 extreme_ret
        {"source": "test", "date": "2026-01-01", "features": {"verdict": "buy_watch", "score": 55}, "label": "涨"},  # 4a dup
        {"source": "test", "date": "2026-01-01", "features": {"verdict": "buy_watch", "score": 55}, "label": "涨"},  # 4b dup
        {"source": "test", "date": "2026-01-02", "features": {"score": -10}, "label": "跌"},           # 5 negative_score
        {"source": "test", "date": "2026-01-03", "features": {"verdict": "", "score": 50}, "label": "平"},  # 6 missing_verdict
    ]


def selftest() -> int:
    """六类坏行逐一验证检查器能抓到。"""
    bad = _bad_rows()
    violations = check_rows(bad)
    caught_rules = {v[1] for v in violations}
    expected = {"null_date", "future_date", "extreme_ret", "negative_score", "missing_verdict", "duplicate"}
    missed = expected - caught_rules
    for v in violations:
        print(f"  ✓ [{v[1]}] idx={v[0]} | {v[2][:70]}")
    if missed:
        print(f"  ✗ 漏检: {missed}")
        print(f"自检: 失败（{len(missed)} 类漏检）")
        return 2
    print(f"自检: 通过（{len(violations)} 条违规 / {len(bad)} 行，六类全抓）")
    return 0


def main() -> int:
    argv = sys.argv
    if "--selftest" in argv:
        return selftest()
    if "--rows" in argv:
        path = Path(argv[argv.index("--rows") + 1])
        rows = [json.loads(l) for l in io.open(path, encoding="utf-8") if l.strip()]
    else:
        print(__doc__)
        return 1
    violations = check_rows(rows)
    if violations:
        for i, rule, detail in violations:
            print(f"  ✗ [{rule}] idx={i} | {detail}")
        print(f"共 {len(violations)} 条违规 / {len(rows)} 行")
        return 1
    print(f"✓ {len(rows)} 行全部干净")
    return 0


if __name__ == "__main__":
    sys.exit(main())
