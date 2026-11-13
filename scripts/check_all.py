#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三道闸门汇总跑（零依赖，纯标准库）

用法:
    python3 check_all.py <交付目录>
    python3 check_all.py <交付目录> --data {ASIN}_文案数据_{日期}.json
    python3 check_all.py <交付目录> --skip-consistency

依次执行:
    1. check_listing.py        单份内容是否合规（字符/字节/覆盖/重复/禁用词）
    2. check_ai_readiness.py   AI 购物助手能否提取事实（第五版 §2.4）
    3. check_consistency.py    多副本是否一致（json / md / 合并 HTML）

三个都 PASS 才算交付就绪。任一 FAIL 退出码 1，脚本缺失/输入错误退出码 2。
"""

import argparse
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESULT_RE = re.compile(r"^RESULT:\s*(PASS|FAIL)\s*$", re.M)

GATES = [
    ("check_listing.py", "内容合规（硬指标 + 关键词）", "data"),
    ("check_ai_readiness.py", "AI 可提取性（§2.4）", "data"),
    ("check_consistency.py", "多副本一致性", "dir"),
]


def pick_data(directory):
    """交付目录里找最新的 *_文案数据_*.json。"""
    cands = glob.glob(os.path.join(directory, "*_文案数据_*.json"))
    if not cands:
        cands = glob.glob(os.path.join(directory, "*文案数据*.json"))
    if not cands:
        return None
    cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return cands[0]


def run_gate(script, target, extra=None):
    path = os.path.join(HERE, script)
    if not os.path.exists(path):
        return "MISSING", "脚本不存在: %s" % path, ""
    cmd = [sys.executable, path, target] + (extra or [])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    except Exception as ex:
        return "ERROR", "调用失败: %s" % ex, ""
    out = (r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr.strip() else "")
    m = RESULT_RE.findall(r.stdout or "")
    if m:
        return m[-1], "", out
    return ("FAIL" if r.returncode != 0 else "PASS"), "", out


def main():
    ap = argparse.ArgumentParser(description="三道闸门汇总")
    ap.add_argument("directory", help="交付目录（Listing_{ASIN}/）")
    ap.add_argument("--data", help="显式指定文案数据 JSON")
    ap.add_argument("--skip-consistency", action="store_true")
    args = ap.parse_args()

    d = args.directory
    if not os.path.isdir(d):
        sys.stderr.write("不是目录: %s\n" % d)
        return 2

    data = args.data or pick_data(d)
    if not data:
        sys.stderr.write("目录里找不到 *_文案数据_*.json，用 --data 指定\n")
        return 2
    if not os.path.isabs(data):
        data = os.path.join(d, data)

    print("=" * 70)
    print("三道闸门汇总    目录: %s" % d)
    print("文案数据: %s" % os.path.basename(data))
    print("=" * 70)

    summary = []
    for script, label, kind in GATES:
        if script == "check_consistency.py" and args.skip_consistency:
            summary.append(("SKIP", label, script))
            continue
        target = data if kind == "data" else d
        extra = ["--json-report", os.path.join(d, "一致性报告.json")] \
            if script == "check_consistency.py" else []
        status, note, out = run_gate(script, target, extra)
        print("\n" + "-" * 70)
        print("▶ %s  →  %s" % (label, status))
        print("-" * 70)
        if out:
            print(out.rstrip())
        if note:
            print("  " + note)
        summary.append((status, label, script))

    print("\n" + "=" * 70)
    print("汇总")
    print("=" * 70)
    for status, label, script in summary:
        print("  %-8s %-28s %s" % (status, label, script))

    bad = [s for s in summary if s[0] in ("FAIL", "MISSING", "ERROR")]
    print("\nRESULT: %s" % ("PASS" if not bad else "FAIL"))
    print("-" * 70)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
