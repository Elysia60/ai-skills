#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rm_dataset_builder.py — 萤火/csqaq RM 训练数据提取器（2026-11-29 ZCode）

出处：萤火/CS优化与DeepSeek推测-dsh强化路线-20261129.md Part A.1
     （快手 RM/PM 两段式：RM=判卷器学习版。本脚本产出 RM 训练 jsonl。）

数据源（Explore 侦察 2026-11-29 确认，只读打开）：
  astock: data/monitor.db forecast_log（5,814 行=2,907 日×5d/20d 窗）
    → 取 window_days=20 且 judged=1 且 fwd_ret 非空（避免 5d/20d 相关性重复）
    → 特征: verdict/score/components_json 展开(trend/momentum/sentiment/breadth/greed/streak)/缺失数
    → 标签: fwd_ret 三分类（涨/平/跌，平带=|ret|<cost_rt=0.002——跑不赢手续费的信号不算"准"）
  csqaq: data/monitor.db forecast_log（2,176 行，fwd14/fwd30 双窗）
    → 取 fwd14_ret 非空（单窗防相关）
    → 特征: kind/label/score/mfe14/mae14
    → 标签: fwd14_net 三分类（净收益=已扣 3.5% 往返，平带=|net|<0.0035）
统计诚实（L6 教训）：14/20 日窗重叠 → 有效独立样本 ≈ 名义/窗长，输出里带 n_effective 估计。
标注决策（本脚本拍板，可调）：平带阈值=单程成本——原项目无此定义（侦察标"待核验"），
  选成本口径的理由：一个覆盖不了成本的"准"对决策无意义。
"""
import io
import json
import sqlite3
import sys
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ASTOCK_DB = Path(r"C:\Users\14676\Documents\02-项目开发\股市量化\astock-monitor\data\monitor.db")
CSQAQ_DB = Path(r"C:\Users\14676\Documents\02-项目开发\CS2皮肤追踪\csqaq-monitor\data\monitor.db")
OUT_DIR = Path(__file__).parent
ASTOCK_COST_RT = 0.002   # config.json backtest.cost_round_trip
CSQAQ_COST_NET = 0.0035  # 平带口径：净收益 < 0.35% 记"平"（约为往返成本 3.5% 的 1/10 档）


def label3(ret: float, band: float) -> str:
    if ret is None:
        return None
    if ret > band:
        return "涨"
    if ret < -band:
        return "跌"
    return "平"


def build_astock() -> dict:
    if not ASTOCK_DB.exists():
        print(f"astock DB 不存在: {ASTOCK_DB}")
        return {"ok": False}
    conn = sqlite3.connect(f"file:{ASTOCK_DB.as_posix()}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT signal_date, verdict, score, components_json, data_quality_json, fwd_ret, correct "
        "FROM forecast_log WHERE window_days=20 AND judged=1 AND fwd_ret IS NOT NULL").fetchall()
    conn.close()
    out_path = OUT_DIR / "rm_dataset_astock.jsonl"
    counts = {"涨": 0, "平": 0, "跌": 0}
    n = 0
    with io.open(out_path, "w", encoding="utf-8") as f:
        for date, verdict, score, comp_json, dq_json, fwd_ret, correct in rows:
            try:
                comp = json.loads(comp_json) if comp_json else {}
            except Exception:
                comp = {}
            try:
                dq = json.loads(dq_json) if dq_json else {}
            except Exception:
                dq = {}
            lab = label3(fwd_ret, ASTOCK_COST_RT)
            counts[lab] += 1
            rec = {"source": "astock", "date": date, "window": 20,
                   "features": {"verdict": verdict, "score": score,
                                "trend": comp.get("trend"), "momentum": comp.get("momentum"),
                                "sentiment": comp.get("sentiment"), "breadth": comp.get("breadth"),
                                "greed": comp.get("greed"), "streak_up": comp.get("streak_up"),
                                "has_momentum": 0 if comp.get("momentum") is None else 1,
                                "has_breadth": 0 if comp.get("breadth") is None else 1,
                                "missing_cnt": len(dq.get("missing", []) or [])},
                   "label": lab, "fwd_ret": round(fwd_ret, 4),
                   "rule_correct": correct}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return {"ok": True, "rows": n, "counts": counts, "out": str(out_path),
            "n_effective_est": round(n / 20)}


def build_csqaq() -> dict:
    if not CSQAQ_DB.exists():
        print(f"csqaq DB 不存在: {CSQAQ_DB}")
        return {"ok": False}
    src = sqlite3.connect(f"file:{CSQAQ_DB.as_posix()}?mode=ro", uri=True)
    rows = src.execute(
        "SELECT date, kind, label, score, fwd14_net, mfe14, mae14, correct "
        "FROM forecast_log WHERE fwd14_ret IS NOT NULL").fetchall()
    src.close()
    # v2（2026-11-29 · DSH 审计修正）：
    # ① mfe14/mae14 移出 features——它们是前向 14 日极值（事后量），进特征=目标泄漏
    #    （涨/平类 100% 可分）；降级为 eval_meta 只作离线评估。
    # ② (date) 重复 36 行 → 按日期去重保首条。
    seen_date = set()
    dedup_rows = []
    for r in rows:
        if r[0] in seen_date:
            continue
        seen_date.add(r[0])
        dedup_rows.append(r)
    out_path = OUT_DIR / "rm_dataset_csqaq.jsonl"
    counts = {"涨": 0, "平": 0, "跌": 0}
    n = 0
    with io.open(out_path, "w", encoding="utf-8") as f:
        for date, kind, label, score, fwd14_net, mfe14, mae14, correct in dedup_rows:
            lab = label3(fwd14_net, CSQAQ_COST_NET)
            counts[lab] += 1
            rec = {"source": "csqaq", "date": date, "window": 14,
                   "features": {"kind": kind, "bucket": label, "score": score},
                   "eval_meta": {"mfe14": mfe14, "mae14": mae14},
                   "label": lab, "fwd14_net": round(fwd14_net, 4), "rule_correct": correct}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return {"ok": True, "rows": n, "counts": counts, "out": str(out_path),
            "n_effective_est": round(n / 14)}


def main() -> int:
    r1 = build_astock()
    r2 = build_csqaq()
    # v2（2026-11-29 · DSH 审计修正）：时间切分——按日期序 80/20，杜绝随机切分的同窗泄漏
    import hashlib as _hl
    for path_key, r in (("rm_dataset_astock.jsonl", r1), ("rm_dataset_csqaq.jsonl", r2)):
        if not r.get("ok"):
            continue
        p = OUT_DIR / path_key
        rows = [json.loads(l) for l in io.open(p, encoding="utf-8") if l.strip()]
        rows.sort(key=lambda x: x["date"])
        cut = int(len(rows) * 0.8)
        for i, row in enumerate(rows):
            row["split"] = "train" if i < cut else "eval"
        with io.open(p, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        digest = _hl.md5(io.open(p, "rb").read()).hexdigest()[:16]
        print(f"{path_key}: {len(rows)} 行（train {cut} / eval {len(rows)-cut}）sha256[:16]={digest}")
    for name, r in (("astock", r1), ("csqaq", r2)):
        if r.get("ok"):
            print(f"{name}: {r['rows']} 行 → 标签分布: {r['counts']} ｜ 有效独立样本估计 ≈ {r['n_effective_est']}（窗重叠 L6 折扣）")
        else:
            print(f"{name}: 失败")
    return 0


if __name__ == "__main__":
    sys.exit(main())
