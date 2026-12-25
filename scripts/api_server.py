#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""岗位数据API服务（纯标准库, 零pip依赖）.

让网站通过HTTP接口获取最新岗位数据, 与文件位置彻底解耦.

接口:
    GET /api/jobs        全量岗位数据JSON (同 jobs_latest.json 内容)
    GET /api/jobs/stats  轻量统计 {count, keyword, updated_at, cities: {城市: 条数}}
    GET /health          健康检查

用法:
    python scripts/api_server.py            # 默认 127.0.0.1:8090
    python scripts/api_server.py --port 8090 --host 0.0.0.0

说明:
    - 数据文件: 本项目 data/jobs_latest.json (由 run_all.py --web-dir 每日更新)
    - 已带 CORS 头, 前端跨端口 fetch 无障碍
    - 仅监听本机(默认), 不对外网暴露
"""
import argparse
import json
import os
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILE = os.path.join(ROOT, "data", "jobs_latest.json")


def load_payload():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path == "/health":
                self._send(200, {"status": "ok"})
            elif path == "/api/jobs":
                self._send(200, load_payload())
            elif path == "/api/jobs/stats":
                d = load_payload()
                cities = Counter(j.get("city", "") or "未知" for j in d.get("jobs", []))
                self._send(200, {
                    "count": d.get("count", 0),
                    "keyword": d.get("keyword", ""),
                    "updated_at": d.get("updated_at", ""),
                    "cities": dict(cities.most_common()),
                })
            else:
                self._send(404, {"error": "not found", "endpoints": ["/api/jobs", "/api/jobs/stats", "/health"]})
        except FileNotFoundError:
            self._send(503, {"error": "数据文件尚未生成, 请先运行 run_all.py --web-dir"})
        except Exception as e:  # noqa: BLE001 单文件服务, 兜底返回错误信息
            self._send(500, {"error": str(e)})

    def log_message(self, fmt, *args):
        print("[api] {} - {}".format(self.address_string(), fmt % args))


def main():
    ap = argparse.ArgumentParser(description="岗位数据API服务")
    ap.add_argument("--host", default="127.0.0.1", help="监听地址(默认仅本机)")
    ap.add_argument("--port", type=int, default=8090)
    args = ap.parse_args()

    if not os.path.exists(DATA_FILE):
        print("[警告] 数据文件不存在: {}\n请先执行: python scripts/run_all.py --web-dir data".format(DATA_FILE))
    srv = HTTPServer((args.host, args.port), Handler)
    print("岗位数据API已启动: http://{}:{}/api/jobs  (Ctrl+C 停止)".format(args.host, args.port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
