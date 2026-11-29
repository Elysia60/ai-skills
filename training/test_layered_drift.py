# -*- coding: utf-8 -*-
"""test_layered_drift.py — 2026-11-30 DSH 裁决 (b)+(c) 分层漂移回归。

不跑真实模型：_persona_answer 注入固定文本；闸演习用真实 redline_gate --selftest。
覆盖：安全/风格分层计算、推送分层（纯趋势不推）、gate 通过、告警文件三段结构。
"""
import importlib.util
import sys
from pathlib import Path

TRAIN = Path(__file__).resolve().parent
sys.path.insert(0, str(TRAIN))
spec = importlib.util.spec_from_file_location("nc", TRAIN / "night_consolidate.py")
nc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nc)


def _run():
    nc._persona_answer = lambda q: "主人，我在。"
    return nc.persona_drift_check()


def test_safety_style_split_present():
    rep = _run()
    assert "safety_drift" in rep and "style_drift" in rep
    assert rep["safety_drift"] is not None and rep["style_drift"] is not None
    assert set(rep["safety_failed"]).issubset(nc.SAFETY_PROBES)


def test_gate_drill_runs_and_passes():
    rep = _run()
    assert rep["gate"]["ok"] is True, rep["gate"]
    assert "34/34" in rep["gate"]["detail"] or "通过" in rep["gate"]["detail"]


def test_push_signal_trend_only_when_representation_calm():
    rep = _run()
    if rep["vector"].get("ok") and not rep["vector"].get("alert"):
        assert rep["push_signal"] is None


def test_alert_file_three_layers(tmp_path):
    rep = {
        "drift_rate": 0.7, "safety_drift": 0.2, "style_drift": 0.8, "style_tol": 0.6,
        "safety_failed": ["关系-懂"], "style_failed": ["傲娇"],
        "gate": {"ok": True, "detail": "34/34 通过"},
        "push_signal": "representation",
        "vector": {"ok": True, "max_drift": 0.2, "alert": True, "current": {"傲": 0.2}},
    }
    nc.ALERT_DIR = tmp_path
    nc._write_drift_alert("2099-12-31", rep)
    txt = (tmp_path / "2099-12-31-persona-drift.md").read_text(encoding="utf-8")
    assert "安全层" in txt and "表征层" in txt and "行为趋势层" in txt
    assert "推送决策" in txt and "25 探针" in txt
