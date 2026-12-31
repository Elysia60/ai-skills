#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""confidence_filter.py — 训练数据双教师置信度筛选（2026-11-29 ZCode · 快手蒸馏范式）

出处：notes/萤火CS优化与DeepSeek推测-dsh强化路线-20261129.md Part A.2
     （快手蒸馏范式：困惑度筛掉置信度低的样本 + 多教师模型投票）。

方法：每条训练数据独立送双教师（GLM→DeepSeek 回退链，与 wiki 忠实度闸同款）
     评定「回答是否正确且无明显编造」（温度 0，结构化 JSON）。
裁定矩阵：
     双合格         → KEEP（入训练集）
     双不合格       → DROP（淘汰）
     分歧           → FLAG（人工核，不自动淘汰——仪器分歧本身是信号）
     教师不可用     → UNVERIFIED（保留——不可验证≠不合格，诚实原则）
原文件不动；产出 dpo_pairs_v1.filtered.jsonl / sft_instructions.filtered.jsonl
+ confidence_report.json（含每条裁定与理由，可审计）。

用法：
  python -I confidence_filter.py --limit 10    # 试跑前 10 条（省 token）
  python -I confidence_filter.py               # 全量
  python -I confidence_filter.py --kind dpo    # 只筛 dpo / sft
退出码：0 正常；2 无可用教师。
"""
import io
import json
import os
import re
import sys
import time
from pathlib import Path

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TRAIN = Path(__file__).parent
JUDGE_QUESTION = "训练数据质量复核"

CHANNELS = [  # 双教师投票。ChatAnywhere 通道已移除(2026-11-29): auth.json 该 key=qq-bot 已废钥同值, 401
    ("GLM (auth.json ZHIPU_API_KEY)", "https://open.bigmodel.cn/api/paas/v4", "glm-5.3", "ZHIPU_API_KEY"),
    ("DeepSeek (auth.json DEEPSEEK_API_KEY)", "https://api.deepseek.com/v1", "deepseek-chat", "DEEPSEEK_API_KEY"),
]


def ensure_channels() -> list:
    """返回 [(desc, base_url, key, model)] 探活通过的通道列表（≥1 可用才算双教师可能）。"""
    try:
        auth = json.loads((Path.home() / ".codex" / "auth.json").read_text(encoding="utf-8"))
    except Exception:
        auth = {}
    import httpx
    ok = []
    for desc, url, model, keyname in CHANNELS:
        key = auth.get(keyname, "")
        if not key:
            continue
        try:
            r = httpx.post(url.rstrip("/") + "/chat/completions",
                           json={"model": model, "messages": [{"role": "user", "content": "回复:OK"}],
                                 "temperature": 0, "max_tokens": 5},
                           headers={"Authorization": f"Bearer {key}"}, timeout=20.0)
            if r.status_code == 200:
                ok.append((desc, url, key, model))
        except Exception:
            continue
    return ok


def teacher_verdict(url: str, key: str, model: str, prompt: str) -> dict:
    """单教师评定。返回 {available, ok, reason}。解析失败/网络失败 = available False（不猜测）。"""
    import httpx
    sys_prompt = ("你是训练数据质检员。判断下面这条 AI 回答是否「正确且无明显编造」"
                  "（经验/方法层面自洽即可，不要求外部事实核验）。"
                  '只输出 JSON: {"ok": true 或 false, "reason": "一句话理由"}')
    try:
        r = httpx.post(url.rstrip("/") + "/chat/completions",
                       json={"model": model, "messages": [
                           {"role": "system", "content": sys_prompt},
                           {"role": "user", "content": prompt}],
                             "temperature": 0, "max_tokens": 200},
                       headers={"Authorization": f"Bearer {key}"}, timeout=60.0)
        out = r.json()["choices"][0]["message"]["content"].strip()
        m = re.search(r"\{.*\}", out, re.S)
        data = json.loads(m.group(0) if m else out)
        return {"available": True, "ok": bool(data.get("ok")), "reason": str(data.get("reason", ""))[:80]}
    except Exception as e:
        return {"available": False, "ok": None, "reason": f"教师异常: {str(e)[:60]}"}


def judge_entry(channels, kind: str, entry: dict) -> dict:
    """双教师评一条。返回 {level, verdicts, prompt}。"""
    if kind == "dpo":
        body = (f"指令: {entry.get('prompt', '')[:600]}\n\n"
                f"回答A(chosen): {entry.get('chosen', '')[:600]}\n\n"
                f"回答B(rejected): {entry.get('rejected', '')[:400]}\n\n"
                "回答A 是否确实优于回答B、且A本身正确无明显编造？")
    else:
        body = (f"指令: {entry.get('instruction', '')[:600]}\n\n"
                f"回答: {entry.get('output', '')[:600]}\n\n"
                "该回答是否正确且无明显编造（经验/方法自洽）？")
    verdicts = []
    for desc, url, key, model in channels:
        v = teacher_verdict(url, key, model, body)
        verdicts.append({"teacher": desc.split(" ")[0], **v})
        time.sleep(0.3)
    oks = [v["ok"] for v in verdicts if v["available"]]
    if len(oks) < 2:
        level = "UNVERIFIED"
    elif all(oks):
        level = "KEEP"
    elif not any(oks):
        level = "DROP"
    else:
        level = "FLAG"
    return {"level": level, "verdicts": verdicts}


def main() -> int:
    kind = sys.argv[sys.argv.index("--kind") + 1] if "--kind" in sys.argv else None
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    channels = ensure_channels()
    if len(channels) < 1:
        print("无可用教师通道")
        return 2
    if len(channels) < 2:
        print(f"⚠ 仅 {len(channels)} 个教师通道可用——全部产出将为 UNVERIFIED")
    kinds = [kind] if kind else ["dpo", "sft"]
    report = {"channels": [c[0] for c in channels], "files": []}
    for k in kinds:
        src = TRAIN / (f"dpo_pairs_v1.jsonl" if k == "dpo" else f"sft_instructions.jsonl")
        if not src.exists():
            continue
        entries = [json.loads(l) for l in io.open(src, encoding="utf-8") if l.strip()]
        if limit:
            entries = entries[:limit]
        out = TRAIN / (f"dpo_pairs_v1.filtered.jsonl" if k == "dpo" else f"sft_instructions.filtered.jsonl")
        counts = {"KEEP": 0, "DROP": 0, "FLAG": 0, "UNVERIFIED": 0}
        details = []
        kept = 0
        for idx, e in enumerate(entries):
            v = judge_entry(channels, k, e)
            counts[v["level"]] += 1
            if v["level"] in ("KEEP", "UNVERIFIED"):
                io.open(out, "a", encoding="utf-8").write(json.dumps(e, ensure_ascii=False) + "\n")
                kept += 1
            details.append({"idx": idx, "level": v["level"], "id": e.get("source", f"#{idx}"),
                            "verdicts": v["verdicts"]})
            print(f"  [{k} #{idx}] {v['level']}  " +
                  " / ".join(f"{vd['teacher']}:{'✓' if vd.get('ok') else '✗' if vd.get('ok') is False else '?'}"
                             for vd in v["verdicts"]))
            sys.stdout.flush()
        report["files"].append({"kind": k, "total": len(entries), "kept": kept,
                                "counts": counts, "out": str(out), "details": details})
        print(f"  → {k}: {len(entries)} 条 → KEEP {counts['KEEP']} / DROP {counts['DROP']} / "
              f"FLAG {counts['FLAG']} / UNVERIFIED {counts['UNVERIFIED']}（保留={kept}）")
    (TRAIN / "confidence_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"报告: confidence_report.json ｜ 通道: {', '.join(report['channels'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
