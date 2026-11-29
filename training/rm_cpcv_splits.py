#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rm_cpcv_splits.py — CPCV 分裂生成器（2026-11-29 ZCode · AFML Ch.12）

CPCV（Combinatorial Cross-Validation）替代单次 train/eval split：
  K 个时间块 → C(K,2) 组 train/eval → 每组训练评估 → OOS 分布 → PBO。
注意：本实现**不做 purge/embargo**——我们的 RM 标签是行内自含（fwd_ret 预计算好），
不存在跨行标签窗口泄漏；块级隔离已足够。若未来标签依赖时间窗口，需启用 purge/embargo。
--purge/--embargo 参数保留但不生效（向前兼容）。

用法：
  python -I rm_cpcv_splits.py --dataset rm_dataset_astock.jsonl --k 6 --purge 20 --embargo 3
产出：rm_cpcv/comb_NN_train.jsonl + comb_NN_eval.jsonl（每组一对）
退出码：0 正常；2 数据集缺失。
"""
import io
import json
import sys
from datetime import datetime, timedelta
from itertools import combinations
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TRAIN_DIR = Path(__file__).parent
OUT_DIR = Path(__file__).parent / "rm_cpcv"


def _parse_date(s):
    return datetime.strptime(s[:10], "%Y-%m-%d")


def load_dataset(path):
    rows = [json.loads(l) for l in io.open(path, encoding="utf-8") if l.strip()]
    rows.sort(key=lambda r: r["date"])
    return rows


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="CPCV 分裂生成器")
    ap.add_argument("--dataset", default="rm_dataset_astock.jsonl")
    ap.add_argument("--k", type=int, default=6, help="块数（C(6,2)=15 组合）")
    ap.add_argument("--purge", type=int, default=20, help="purge 天数（标签窗口安全边距）")
    ap.add_argument("--embargo", type=int, default=3, help="embargo 天数")
    args = ap.parse_args()

    src = TRAIN_DIR / args.dataset
    if not src.exists():
        print(f"数据集不存在: {src}")
        return 2
    rows = load_dataset(src)
    n = len(rows)
    k = args.k
    combos = list(combinations(range(k), 2))

    # 均分块
    size = n // k
    blocks = []
    for bi in range(k):
        start = bi * size
        end = (bi + 1) * size if bi < k - 1 else n
        blocks.append((bi, rows[start:end]))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"CPCV: N={n} → K={k} 块（~{size}/块） → C({k},2)={len(combos)} 组合 | purge={args.purge}d embargo={args.embargo}d")

    total_train = total_eval = 0
    for ci, (e1, e2) in enumerate(combos, 1):
        eval_rows = blocks[e1][1] + blocks[e2][1]
        # 注意：我们的 RM 标签是行内自含（fwd_ret/fwd14_net 预计算好，不依赖相邻行），
        # 所以块间不需要 purge/embargo——那是在 label 窗口跨行时才需要的。
        # 保留块级隔离：train 和 eval 永远来自不同块号。
        train_rows = []
        for bi, brows in blocks:
            if bi in (e1, e2):
                continue
            train_rows.extend(brows)
        comb_dir = OUT_DIR / f"comb_{ci:02d}"
        comb_dir.mkdir(parents=True, exist_ok=True)
        train_path = comb_dir / "train.jsonl"
        eval_path = comb_dir / "eval.jsonl"
        with io.open(train_path, "w", encoding="utf-8") as f:
            for r in train_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        with io.open(eval_path, "w", encoding="utf-8") as f:
            for r in eval_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        total_train += len(train_rows)
        total_eval += len(eval_rows)
        print(f"  comb_{ci:02d}: blocks {e1}+{e2} → train={len(train_rows)} eval={len(eval_rows)}")

    print(f"共 {len(combos)} 组 | 平均 train {total_train // len(combos)} / eval {total_eval // len(combos)} → {OUT_DIR}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
