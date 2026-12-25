#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键采集+清洗流水线（自包含, 仅标准库）

流程:
  1. 智联招聘采集(主源, 含完整岗位JD)
  2. 职友集采集(补充源, 含薪资/学历/经验等列表信息)
  3. 合并清洗去重 -> data/cleaned_jobs.csv

用法:
  python scripts/run_all.py                     # 默认参数跑全流程
  python scripts/run_all.py --pages 3 --cities 北京,上海   # 自定义参数
任一步骤失败不影响后续步骤。
"""
import argparse
import csv
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable or "py"

DEFAULT_KEYWORD = "AI应用工程师"
DEFAULT_CITIES = "全国"


def _keep_awake():
    """运行期间阻止系统重新进入睡眠(定时任务被唤醒后系统可能再次睡回去,
    导致采集中途进程被挂起/终止)。仅Windows生效, 进程结束后自动恢复。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    except OSError:
        pass


def run(name, cmd):
    print("\n===== [{}] =====".format(name))
    t0 = time.time()
    r = subprocess.call(cmd, cwd=ROOT)
    dt = time.time() - t0
    status = "OK" if r == 0 else "FAILED(rc={})".format(r)
    print("----- [{}] {} 用时 {:.0f}s -----".format(name, status, dt))
    return r


def main():
    _keep_awake()
    ap = argparse.ArgumentParser(description="一键采集+清洗")
    ap.add_argument("--keyword", default=DEFAULT_KEYWORD)
    ap.add_argument("--cities", default=DEFAULT_CITIES)
    ap.add_argument("--pages", type=int, default=30, help="智联每城市页数(空页自动停止)")
    ap.add_argument("--delay", type=float, default=0.9, help="智联请求间隔秒")
    ap.add_argument("--out-prefix", default="data", help="数据目录")
    ap.add_argument("--web-dir", default="", help="[可选] 网站数据目录, 设置后自动导出jobs_latest.json供前端fetch展示")
    ap.add_argument("--skip-jobui", action="store_true", help="跳过职友集采集(演示/频控时使用)")
    args = ap.parse_args()

    data = os.path.join(ROOT, args.out_prefix)
    os.makedirs(data, exist_ok=True)
    raw_zl = os.path.join(data, "raw_zhaopin.csv")
    raw_ju = os.path.join(data, "raw_jobui.csv")
    cleaned = os.path.join(data, "cleaned_jobs.csv")

    rc_total = 0

    # 1) 智联招聘（主源）
    rc = run("zhaopin", [
        PY, os.path.join("scripts", "fetch_zhaopin.py"),
        "--keyword", args.keyword,
        "--cities", args.cities,
        "--pages", str(args.pages),
        "--delay", str(args.delay),
        "--no-detail",
        "--out", raw_zl,
    ])
    if rc != 0:
        rc_total |= 1

    # 2) 职友集（补充源; 无分页参数, 通过多城市多关键词扩容）
    if args.skip_jobui:
        print("\n===== [jobui] =====\n[跳过] --skip-jobui 已指定\n----- [jobui] SKIPPED -----")
    else:
        rc = run("jobui", [
            PY, os.path.join("scripts", "fetch_jobui.py"),
            "--keyword", args.keyword,
            "--cities", args.cities,
            "--delay", "2.8",
            "--out", raw_ju,
        ])
        if rc != 0:
            rc_total |= 2

    # 3) 清洗合并（存在的原始文件都合并进去）
    inputs = [p for p in (raw_zl, raw_ju) if os.path.exists(p)]
    if not inputs:
        print("[错误] 未产出任何原始数据文件", file=sys.stderr)
        return 4
    rc = run("clean", [
        PY, os.path.join("scripts", "clean_data.py"),
        "--input", ",".join(inputs),
        "--out", cleaned,
    ])
    if rc != 0:
        rc_total |= 8

    # 4.5) 按日期归档快照(定时任务每日覆盖cleaned_jobs.csv, 归档保留历史供趋势分析)
    if os.path.exists(cleaned):
        archive = os.path.join(data, "archive")
        os.makedirs(archive, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        snap = os.path.join(archive, "cleaned_{}.csv".format(stamp))
        try:
            import shutil
            shutil.copy2(cleaned, snap)
            print("[归档] {} -> {}".format(cleaned, snap))
        except OSError as e:
            print("[警告] 归档失败: {}".format(e), file=sys.stderr)

    # 4.55) 导出前端JSON(部署到网站同机时, --web-dir 指向网站数据目录, 前端fetch展示)
    if args.web_dir and os.path.exists(cleaned):
        web_json = os.path.join(args.web_dir, "jobs_latest.json")
        rc = run("export-json", [
            PY, os.path.join("scripts", "export_json.py"),
            "--input", cleaned,
            "--out", web_json,
        ])
        if rc != 0:
            rc_total |= 64

    # 4.6) 数据质量守门: 异常时落盘醒目告警文件(DATA_ALERT.txt)并置非零退出码,
    #      避免定时任务在无人值守时静默产出坏数据
    alert_path = os.path.join(ROOT, "DATA_ALERT.txt")
    alert, n_rows, n_jd = [], 0, 0
    try:
        with open(cleaned, "r", encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                n_rows += 1
                if (r.get("description") or "").strip():
                    n_jd += 1
    except OSError as e:
        alert.append("无法读取清洗结果: {}".format(e))
    if n_rows < 50:
        alert.append("有效岗位仅{}条(阈值50, 严格同名口径下单轮量级变小)".format(n_rows))
    elif n_jd == 0:
        alert.append("岗位要求(description)全部为空")
    elif n_jd * 2 < n_rows:
        alert.append("岗位要求覆盖率仅{}/{}".format(n_jd, n_rows))
    if alert:
        with open(alert_path, "w", encoding="utf-8") as fh:
            fh.write("数据质量告警 @ {}\n".format(time.strftime("%Y-%m-%d %H:%M:%S")))
            for a in alert:
                fh.write("- {}\n".format(a))
            fh.write("排查: 查看 logs/ 下最新日志\n")
        rc_total |= 16
        for a in alert:
            print("[守门告警] {}".format(a), file=sys.stderr)
    elif os.path.exists(alert_path):
        try:
            os.remove(alert_path)
            print("[守门] 数据正常, 已清除历史告警文件")
        except OSError:
            pass
    else:
        print("[守门] 数据正常: {}条, JD覆盖{}".format(n_rows, n_jd))

    return rc_total


if __name__ == "__main__":
    sys.exit(main())
