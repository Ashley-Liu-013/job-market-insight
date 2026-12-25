#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把清洗后的岗位CSV导出为前端友好的JSON文件(UTF-8), 供网站直接fetch展示.

用法:
    python export_json.py --input data/cleaned_jobs.csv --out <网站目录>/jobs_latest.json

设计要点:
    - 输出文件名固定 jobs_latest.json (内容滚动更新, 前端无需"找最新文件"逻辑)
    - ensure_ascii=False + utf-8, 保证中文原样可读
    - 字段精简为前端展示所需, 减小传输体积
    - 原子写入(先写临时文件再替换), 避免前端读到写一半的文件
"""
import argparse
import csv
import json
import os
import sys
import tempfile
import time

# 前端展示所需字段(源CSV列名 -> JSON字段名)
FIELDS = [
    ("title", "title"),
    ("company", "company"),
    ("city", "city"),
    ("district", "district"),
    ("salary_text", "salary"),
    ("salary_min", "salary_min"),
    ("salary_max", "salary_max"),
    ("experience", "experience"),
    ("degree", "degree"),
    ("industry", "industry"),
    ("company_size", "company_size"),
    ("description", "description"),
    ("publish_date", "publish_date"),
    ("url", "url"),
    ("search_keyword", "keyword"),
]


def main():
    ap = argparse.ArgumentParser(description="清洗CSV -> 前端JSON")
    ap.add_argument("--input", required=True, help="清洗后的CSV路径")
    ap.add_argument("--out", required=True, help="输出JSON完整路径(含文件名)")
    args = ap.parse_args()

    if not os.path.exists(args.input):
        print("[错误] 输入不存在: {}".format(args.input), file=sys.stderr)
        return 1

    jobs = []
    with open(args.input, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            jobs.append({js: row.get(col, "") for col, js in FIELDS})

    payload = {
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(jobs),
        "keyword": jobs[0]["keyword"] if jobs else "",
        "jobs": jobs,
    }

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    # 原子写入: 临时文件+替换, 前端不会读到半截数据
    fd, tmp = tempfile.mkstemp(suffix=".json", dir=out_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        os.replace(tmp, args.out)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    print("[导出] {} 条 -> {} ({} KB)".format(
        len(jobs), args.out,
        os.path.getsize(args.out) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
