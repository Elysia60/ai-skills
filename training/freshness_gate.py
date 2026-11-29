#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freshness_gate.py — 数据新鲜度门禁（2026-11-29 ZCode · Concretum 首课落地）

理论出处：Concretum "Building Reliable Trading Systems" 10 课之首——
「静默失败」是企业级最危险的失败形态：数据源断连后行情停更但连接看似健康。
解法 = per-table last-update 时间戳监控 + 硬门禁（超时即 FAIL，不 WARN）。

适用：萤火(astock-monitor) + csqaq-monitor 的 SQLite 核心表。
用法：
  python -I freshness_gate.py                        # 全部表
  python -I freshness_gate.py --project astock       # 只查萤火
  python -I freshness_gate.py --json                 # 机器可读
退出码：0=全部新鲜，1=有表超时。
每张表/字段的时间戳列名和预期节奏写在上面的 RULES 里，加表就加一条。
"""
import io
import json
import sqlite3
import sys
import time
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ASTOCK_DB = Path(r"C:\Users\14676\Documents\02-项目开发\股市量化\astock-monitor\data\monitor.db")
CSQAQ_DB = Path(r"C:\Users\14676\Documents\02-项目开发\CS2皮肤追踪\csqaq-monitor\data\monitor.db")

# 规则表：(项目名, db路径, 表名, 时间戳列, 最大允许间隔小时, 描述)
RULES = [
    ("astock", ASTOCK_DB, "forecast_log", "signal_date", 72, "预测信号（3 天容忍=周末+节假日）"),
    ("csqaq", CSQAQ_DB, "forecast_log", "date", 72, "CS2 预测信号（同上）"),
    ("csqaq", CSQAQ_DB, "forecast_log", "graded_at", 168, "判卷时间戳（7 天=周度批量对账）"),
]


def _max_ts(db_path, table, col):
    """取表中该列的最大值（字符串比较即可，ISO 日期/时间戳天然有序）。"""
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        row = conn.execute(f"SELECT MAX({col}) FROM {table}").fetchone()
        return row[0] if row else None
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()


def run(projects=None):
    results = []
    now = time.time()
    for proj, db, table, col, max_hours, desc in RULES:
        if projects and proj not in projects:
            continue
        if not db.exists():
            results.append({"project": proj, "table": table, "col": col,
                            "status": "FAIL", "detail": f"DB 不存在: {db}"})
            continue
        ts = _max_ts(db, table, col)
        if ts is None:
            results.append({"project": proj, "table": table, "col": col,
                            "status": "FAIL", "detail": f"MAX({col}) 为空"})
            continue
        try:
            ts_clean = str(ts)[:19].replace("T", " ")
            ts_epoch = time.mktime(time.strptime(ts_clean, "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            try:
                ts_clean = str(ts)[:10]
                ts_epoch = time.mktime(time.strptime(ts_clean, "%Y-%m-%d"))
            except ValueError:
                results.append({"project": proj, "table": table, "col": col,
                                "status": "WARN", "detail": f"时间戳格式异常: {ts}"})
                continue
        age_hours = (now - ts_epoch) / 3600
        if age_hours > max_hours:
            results.append({"project": proj, "table": table, "col": col,
                            "status": "FAIL",
                            "detail": f"{desc}: 最后更新 {ts_clean}（{age_hours:.0f}h 前，超 {max_hours}h 门禁）"})
        else:
            results.append({"project": proj, "table": table, "col": col,
                            "status": "OK",
                            "detail": f"{desc}: {age_hours:.1f}h 前（门禁 {max_hours}h）"})
    return results


def main() -> int:
    projects = None
    as_json = "--json" in sys.argv
    if "--project" in sys.argv:
        projects = [sys.argv[sys.argv.index("--project") + 1]]
    results = run(projects)
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        fails = sum(1 for r in results if r["status"] == "FAIL")
        for r in results:
            mark = "✓" if r["status"] == "OK" else ("✗" if r["status"] == "FAIL" else "△")
            print(f"  {mark} [{r['status']}] {r['project']}.{r['table']}.{r['col']} ｜ {r['detail']}")
        print(f"\n新鲜度门禁：{len(results)} 项，FAIL {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    import json
    sys.exit(main())
