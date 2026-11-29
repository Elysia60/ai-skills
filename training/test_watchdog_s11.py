# -*- coding: utf-8 -*-
"""test_watchdog_s11.py — 看门狗 S11 信号新鲜度自愈测试(2026-11-29 · 依赖全注入)

四族: 新鲜绿 / 缺口+首触发黄(含 schtasks 调用)/ 同日重复触发红 / fail-open。
schtasks 调用被 monkeypatch 拦截——测试绝不真触发计划任务。
"""
import json
import sqlite3
import sys
import tempfile
import time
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


class S12S13Test(unittest.TestCase):
    """S12 情绪状态(自愈=decay) + S13 陪护时间线(只告警不代修) — 依赖全注入。"""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.state = Path(self.td.name) / "情绪状态.json"
        self.timeline = Path(self.td.name) / "时间线.txt"
        self.mark_dir = Path(self.td.name)
        self.decays = []
        self._orig_run = W.subprocess.run

        def fake_run(cmd, **kw):
            self.decays.append(cmd)
            class R:
                returncode = 0
            return R()
        W.subprocess.run = fake_run
        self._write(self.state, "state")
        self._write(self.timeline, "timeline")
        self.today = date(2026, 11, 29)

    def tearDown(self):
        W.subprocess.run = self._orig_run
        self.td.cleanup()

    def _write(self, p, text, age_h=0.0):
        p.write_text(text, encoding="utf-8")
        if age_h:
            old = time.time() - age_h * 3600
            import os
            os.utime(p, (old, old))

    def _s12(self, trigger=True):
        return None  # 已由 W._stale_rows 直测取代(保留占位避免误用)

    def test_s12_fresh_green(self):
        rows = W._stale_rows(str(self.state), "S12 情绪状态", 48)
        self.assertEqual(rows[0][0], "绿")

    def test_s12_stale_yellow_with_selfheal_once(self):
        """陈旧 72h → 黄 + decay 被调一次 + 标记落盘;同日重复 → 不再调。"""
        self._write(self.state, "state", age_h=72)
        rows = W._stale_rows(str(self.state), "S12 情绪状态", 48,
                             selfheal=lambda: self.decays.append("decay"),
                             today=self.today, marker_dir=str(self.mark_dir))
        self.assertEqual(rows[0][0], "黄")
        self.assertIn("已触发当日自愈", rows[0][2])
        self.assertEqual(self.decays, ["decay"])
        rows2 = W._stale_rows(str(self.state), "S12 情绪状态", 48,
                              selfheal=lambda: self.decays.append("decay"),
                              today=self.today, marker_dir=str(self.mark_dir))
        self.assertIn("当日自愈已触发过", rows2[0][2])
        self.assertEqual(self.decays, ["decay"])  # 不重复

    def test_s12_missing_file_yellow(self):
        self.state.unlink()
        rows = W._stale_rows(str(self.state), "S12 情绪状态", 48)
        self.assertEqual(rows[0][0], "黄")
        self.assertIn("不存在", rows[0][2])

    def test_s13_timeline_stale_red_no_fake_heal(self):
        """时间线断链 → 红(安全级),且没有自愈动作(她域不代修)。"""
        self._write(self.timeline, "t", age_h=120)  # >96h
        rows = W._stale_rows(str(self.timeline), "S13 陪护时间线", 48, red_h=96)
        self.assertEqual(rows[0][0], "红")
        self.assertIn("安全级", rows[0][2])

    def test_s13_timeline_warning_band(self):
        self._write(self.timeline, "t", age_h=60)  # 48-96h 之间
        rows = W._stale_rows(str(self.timeline), "S13 陪护时间线", 48, red_h=96)
        self.assertEqual(rows[0][0], "黄")

    def test_s13_timeline_fresh_green(self):
        rows = W._stale_rows(str(self.timeline), "S13 陪护时间线", 48, red_h=96)
        self.assertEqual(rows[0][0], "绿")


class S14Test(unittest.TestCase):
    """S14 推送新鲜度: 存在性绿/缺失自愈一次/同日重复红/dry-run/时段外绿。"""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.pro = Path(self.td.name) / "pro"
        self.pro.mkdir()
        self.mark = Path(self.td.name) / "s14-marker.txt"
        self.heals = []
        self._orig = W.subprocess.run

    def tearDown(self):
        self.td.cleanup()

    def _check(self, today, now_h, trigger=True):
        return W.check_push_freshness(today=today, now_h=now_h, trigger=trigger,
                                      pro_dir=str(self.pro), mark_path=str(self.mark),
                                      train_dir=r"C:\Users\14676\.zcode\workspace\default\ai-skills\training",
                                      codex_dir=r"C:\Users\14676\Documents\Codex",
                                      runner=lambda cmd: self.heals.append(cmd))

    def test_morning_exists_green(self):
        today = date(2026, 11, 30)
        (self.pro / f"{today.isoformat()}-晨报.md").write_text("晨报", encoding="utf-8")
        rows = self._check(today, 10)
        self.assertEqual(rows[0][0], "绿")
        self.assertEqual(self.heals, [])

    def test_morning_missing_selfheal_once(self):
        today = date(2026, 11, 30)
        rows = self._check(today, 10)
        self.assertEqual(rows[0][0], "黄")
        self.assertIn("已触发", rows[0][2])
        self.assertEqual(len(self.heals), 1)
        self.assertEqual(self.mark.read_text(encoding="utf-8"), today.isoformat())
        rows2 = self._check(today, 11)
        self.assertEqual(rows2[0][0], "红")  # 同日自愈已用,仍缺
        self.assertEqual(len(self.heals), 1)

    def test_off_hours_green(self):
        rows = self._check(date(2026, 11, 30), 7)
        self.assertEqual(rows[0][0], "绿")
        self.assertIn("无应达推送", rows[0][2])

    def test_dry_run_no_heal(self):
        rows = self._check(date(2026, 11, 30), 10, trigger=False)
        self.assertEqual(rows[0][0], "黄")
        self.assertEqual(self.heals, [])
        self.assertFalse(self.mark.exists())

    def test_monday_weekly_check(self):
        """周一 13:00 → 晨报+治理周报双检。"""
        monday = date(2026, 11, 30)  # 2026-11-30 是周一
        self.assertEqual(monday.weekday(), 0)
        rows = self._check(monday, 13, trigger=False)
        names = [r[2] for r in rows]
        self.assertTrue(any("晨报" in n for n in names))
        self.assertTrue(any("治理周报" in n for n in names))


if __name__ == "__main__":
    unittest.main()
