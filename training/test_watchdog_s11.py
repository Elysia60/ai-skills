# -*- coding: utf-8 -*-
"""test_watchdog_s11.py — 看门狗 S11 信号新鲜度自愈测试(2026-11-29 · 依赖全注入)

四族: 新鲜绿 / 缺口+首触发黄(含 schtasks 调用)/ 同日重复触发红 / fail-open。
schtasks 调用被 monkeypatch 拦截——测试绝不真触发计划任务。
"""
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

CODEX = r"C:\Users\14676\Documents\Codex"
sys.path.insert(0, CODEX)
import watchdog_v4_checks as W  # noqa: E402

SESSION_DAYS = [date(2026, 11, 20) + timedelta(days=i) for i in range(8)]  # 20~27 连续


class S11Test(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        db = Path(self.td.name) / "monitor.db"
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE forecast_log (signal_date TEXT)")
        conn.close()  # 不关会锁住临时目录清理(WinError 32)
        self.db = str(db)
        self.cache = Path(self.td.name) / "trading_calendar.json"
        self.cache.write_text(json.dumps(
            {"days": [d.isoformat() for d in SESSION_DAYS]}), encoding="utf-8")
        self.mark = Path(self.td.name) / "s11-marker.txt"
        self.triggers = []
        self._orig_run = W.subprocess.run

        def fake_run(cmd, **kw):
            self.triggers.append(cmd)
            class R:
                returncode = 0
            return R()
        W.subprocess.run = fake_run
        self.today = SESSION_DAYS[-1]  # 2026-11-27(交易日当天)

    def tearDown(self):
        W.subprocess.run = self._orig_run
        self.td.cleanup()

    def _check(self, trigger=True):
        return W.check_signal_freshness(db_path=self.db, cache_path=str(self.cache),
                                        marker_path=str(self.mark), today=self.today,
                                        trigger=trigger)

    def _insert_signal(self, d):
        conn = sqlite3.connect(self.db)
        conn.execute("INSERT INTO forecast_log (signal_date) VALUES (?)", (d,))
        conn.commit()
        conn.close()

    def test_fresh_green(self):
        self._insert_signal("2026-11-27")
        lvl, _, msg = self._check()[0]
        self.assertEqual(lvl, "绿")
        self.assertEqual(self.triggers, [])

    def test_gap_triggers_selfheal_yellow(self):
        """缺口 + 当日首触发 → 黄 + schtasks 被调用 + 标记落盘。"""
        self._insert_signal("2026-11-25")  # 落后 2 个交易日
        rows = self._check()
        self.assertEqual(rows[0][0], "黄")
        self.assertIn("2 个交易日", rows[0][2])
        self.assertIn("已触发", rows[0][2])
        self.assertEqual(len(self.triggers), 1)
        self.assertEqual(self.mark.read_text(encoding="utf-8"), self.today.isoformat())

    def test_same_day_retrigger_red(self):
        """同日已触发过仍缺 → 红(自愈失效)。"""
        self._insert_signal("2026-11-25")
        self._check()  # 第一次: 黄+触发
        rows = self._check()  # 第二次: 红
        self.assertEqual(rows[0][0], "红")
        self.assertIn("自愈失效", rows[0][2])
        self.assertEqual(len(self.triggers), 1)  # 不重复拉起

    def test_trigger_false_dry_run(self):
        """trigger=False(检查模式) → 黄只报不修,零副作用。"""
        self._insert_signal("2026-11-25")
        rows = self._check(trigger=False)
        self.assertEqual(rows[0][0], "黄")
        self.assertEqual(self.triggers, [])
        self.assertFalse(self.mark.exists())

    def test_fail_open_db_missing(self):
        rows = W.check_signal_freshness(
            db_path=str(Path(self.td.name) / "nope.db"), cache_path=str(self.cache),
            marker_path=str(self.mark), today=self.today, trigger=False)
        self.assertEqual(rows[0][0], "黄")

    def test_fail_open_calendar_missing(self):
        self._insert_signal("2026-11-25")
        rows = W.check_signal_freshness(
            db_path=self.db, cache_path=str(Path(self.td.name) / "nope.json"),
            marker_path=str(self.mark), today=self.today, trigger=False)
        self.assertEqual(rows[0][0], "黄")
        self.assertIn("日历缓存", rows[0][2])

    def test_weekend_session_semantics(self):
        """周六(非交易日)缺口按交易日计: 11-27(五)信号在 11-28(六)检查 → 绿。"""
        self._insert_signal("2026-11-27")
        rows = W.check_signal_freshness(db_path=self.db, cache_path=str(self.cache),
                                        marker_path=str(self.mark),
                                        today=date(2026, 11, 28), trigger=False)
        self.assertEqual(rows[0][0], "绿")


if __name__ == "__main__":
    unittest.main()
