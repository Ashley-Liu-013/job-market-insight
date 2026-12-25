#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智联招聘岗位采集脚本（仅标准库, 零外部依赖）

接口: https://fe-api.zhaopin.com/c/i/search/positions
特点:
  - PC 端搜索接口, 返回明文 JSON, 无需登录, 相对稳定, 作为主数据源
  - 可抓取岗位详情职位描述（默认开启, 稍慢）; 也可仅抓列表（--no-detail）
  - 内置北上深杭广等城市代码, 如失效可用 --city-codes 覆盖

用法:
  python3 scripts/fetch_zhaopin.py --keyword "AI应用工程师" --cities 北京,上海,深圳,杭州,广州 --pages 2 --out data/raw_zhaopin.csv

参数:
  --keyword     搜索关键词, 多个用英文分号分隔（默认: AI应用工程师）
  --cities      城市列表, 英文逗号分隔（默认: 北京,上海,深圳,杭州,广州）
  --pages       每城市抓取页数（默认 2）
  --page-size   每页条数（默认 30）
  --delay       请求间隔秒数（默认 1.2）
  --with-detail 抓取详情职位描述（默认开启）
  --no-detail   仅抓列表, 不抓详情
  --city-codes  自定义城市代码, 格式: 北京:530,上海:538
  --out         输出 CSV 路径（默认 data/raw_zhaopin.csv）
"""
import argparse
import csv
import json
import os
import random
import re
import sys
import time
import urllib.request

API = "https://fe-api.zhaopin.com/c/i/search/positions"
DETAIL_API = "https://fe-api.zhaopin.com/c/i/job/detail/{job_id}"
CLIENT_ID = "63ce3555-d2f2-470a-80f4-8538cee76c41"

CITY_CODES = {
    "全国": "489", "北京": "530", "上海": "538", "广州": "763",
    "深圳": "765", "杭州": "653", "成都": "801", "武汉": "736",
    "南京": "635", "西安": "854", "苏州": "639",
}

FIELDS = [
    "job_id", "title", "company", "city", "district", "salary_text",
    "salary_min", "salary_max", "salary_months", "experience",
    "exp_min", "exp_max", "degree", "industry", "company_size",
    "welfare", "description", "publish_date", "source", "url", "search_keyword",
]

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")


def clean_text(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


def build_headers():
    return {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://www.zhaopin.com",
        "Referer": "https://www.zhaopin.com/",
        "User-Agent": UA,
        "x-zp-page-code": "4019",
        "x-zp-platform": "13",
        "x-zp-business-system": "1",
    }


def gen_request_id():
    return "{}-{}".format(int(time.time() * 1000), random.randint(100000, 999999))


def http_json(url, payload=None, headers=None, timeout=15):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or build_headers())
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def fetch_list(keyword, city_code, page, page_size):
    _v = "0." + "".join(random.choice("0123456789") for _ in range(8))
    url = "{}?_v={}&x-zp-page-request-id={}&x-zp-client-id={}".format(
        API, _v, gen_request_id(), CLIENT_ID)
    payload = {
        "S_SOU_FULL_INDEX": keyword,
        "S_SOU_WORK_CITY": city_code,
        "order": 4,
        "pageIndex": page,
        "pageSize": page_size,
        "anonymous": 1,
        "eventScenario": "pcSearchedSouSearch",
        "platform": 13,
        "version": "0.0.0",
    }
    j = http_json(url, payload=payload)
    code = j.get("code")
    if code is not None and code != 200:
        raise RuntimeError("接口返回 code={} msg={}".format(code, j.get("message", "")))
    data = j.get("data") or {}
    return data.get("list") or []


def fetch_detail(job_id):
    """抓取职位详情描述（尽力而为, 失败返回空串）"""
    try:
        _v = "0." + "".join(random.choice("0123456789") for _ in range(8))
        url = "{}?_v={}&x-zp-client-id={}".format(
            DETAIL_API.format(job_id=job_id), _v, CLIENT_ID)
        j = http_json(url)
        d = j.get("data")
        text = ""
        if isinstance(d, dict):
            for key in ("jobDetail", "job", "description", "jobDescription", "positionDetail"):
                if d.get(key):
                    text = str(d[key])
                    break
        elif d:
            text = json.dumps(d, ensure_ascii=False)
        return re.sub(r"<[^>]+>", " ", text).strip() if text else ""
    except Exception:
        return ""


def parse_welfare(w):
    if w is None:
        return ""
    if isinstance(w, str):
        return w.strip()
    return "|".join(clean_text(x) for x in w)


def extract_description(it):
    """从列表接口返回的item中提取岗位描述（无需额外详情请求）"""
    text = ""
    # 主路径: jobDetailData.position.desc.description
    jd = it.get("jobDetailData") or {}
    pos = jd.get("position") or {}
    desc = pos.get("desc") or {}
    if isinstance(desc, dict) and desc.get("description"):
        text = str(desc["description"])
    if not text and isinstance(jd, dict):
        # 兼容降级: 遍历jd查找含中文长文本的 description 字段
        stack = [jd]
        while stack and not text:
            cur = stack.pop()
            if isinstance(cur, dict):
                for k, v in cur.items():
                    if (isinstance(v, str) and k.lower() in ("description", "jobdescription", "jobdetail", "positiondetail")
                            and len(v) > 40):
                        text = v
                        break
                    if isinstance(v, (dict, list)):
                        stack.append(v)
            elif isinstance(cur, list):
                for v in cur:
                    if isinstance(v, (dict, list)):
                        stack.append(v)
    # 去HTML标签
    return re.sub(r"<[^>]+>", " ", text).strip() if text else ""


def parse_item(it, keyword, city):
    work_city = clean_text(it.get("workCity")) or city
    desc = extract_description(it)
    # publishTime / publishDate 在 cardCustomJson 里也可能有
    card_custom = {}
    try:
        cc = it.get("cardCustomJson")
        if cc and isinstance(cc, str):
            card_custom = json.loads(cc)
    except Exception:
        card_custom = {}
    publish = clean_text(
        it.get("issueDate") or it.get("updateDate") or it.get("publishTime")
        or card_custom.get("publishTime") or card_custom.get("updateDate")
    )
    return {
        "job_id": str(it.get("jobId") or it.get("positionNumber") or ""),
        "title": clean_text(it.get("name") or it.get("jobName")),
        "company": clean_text(it.get("companyName")),
        "city": work_city,
        "district": clean_text(it.get("workDistrict") or it.get("cityDistrict") or it.get("workArea")),
        "salary_text": clean_text(it.get("salary60") or it.get("salary")),
        "experience": clean_text(it.get("workingExp") or it.get("experience")),
        "degree": clean_text(it.get("education") or it.get("eduLevel")),
        "industry": clean_text(it.get("industryName") or it.get("companyType") or it.get("industry")),
        "company_size": clean_text(it.get("companySize")),
        "welfare": parse_welfare(it.get("welfareLabel") or it.get("welfareLabels")),
        "description": desc,
        "publish_date": publish,
        "source": "zhaopin",
        "url": clean_text(it.get("positionURL") or it.get("jobUrl")),
        "search_keyword": keyword,
    }


def load_existing(path):
    rows = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r:
                    rows.append(r)
    return rows


def write_csv(path, rows, fields):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def main():
    ap = argparse.ArgumentParser(description="智联招聘岗位采集")
    ap.add_argument("--keyword", default="AI应用工程师", help="搜索关键词, 分号分隔多个")
    ap.add_argument("--cities", default="北京,上海,深圳,杭州,广州", help="城市列表, 逗号分隔")
    ap.add_argument("--pages", type=int, default=2, help="每城市抓取页数")
    ap.add_argument("--page-size", type=int, default=30, help="每页条数")
    ap.add_argument("--delay", type=float, default=1.2, help="请求间隔秒数")
    ap.add_argument("--with-detail", dest="with_detail", action="store_true", default=False,
                    help="额外请求详情接口补充描述（详情接口偶发失效时可忽略）")
    ap.add_argument("--no-detail", dest="with_detail", action="store_false",
                    help="仅使用列表接口内嵌的描述（默认, 速度更快）")
    ap.add_argument("--city-codes", default="", help="自定义城市代码, 如 北京:530,上海:538")
    ap.add_argument("--out", default="data/raw_zhaopin.csv", help="输出 CSV 路径")
    args = ap.parse_args()

    codes = dict(CITY_CODES)
    for pair in (args.city_codes or "").split(","):
        k, _, v = pair.partition(":")
        if k.strip() and v.strip():
            codes[k.strip()] = v.strip()

    keywords = [k for k in (s.strip() for s in args.keyword.split(";")) if k]
    cities = [c for c in (s.strip() for s in args.cities.split(",")) if c]

    rows = load_existing(args.out)
    seen = {(r.get("job_id", ""), r.get("url", ""), r.get("title", "")) for r in rows}
    new_count = 0

    print("== 智联招聘采集开始 ==")
    for kw in keywords:
        for city in cities:
            code = codes.get(city)
            if not code:
                print("[跳过] 未找到城市代码: {}（可用 --city-codes 指定）".format(city), file=sys.stderr)
                continue
            for page in range(1, args.pages + 1):
                try:
                    items = fetch_list(kw, code, page, args.page_size)
                except Exception as e:
                    print("[失败] kw={} city={} page={}: {}".format(kw, city, page, e), file=sys.stderr)
                    time.sleep(args.delay)
                    continue
                if not items:
                    print("[空] kw={} city={} page={}, 停止翻页".format(kw, city, page))
                    break
                for it in items:
                    row = parse_item(it, kw, city)
                    key = (row["job_id"], row["url"], row["title"])
                    if key in seen:
                        continue
                    seen.add(key)
                    if args.with_detail and row["job_id"] and not row["description"]:
                        row["description"] = fetch_detail(row["job_id"])
                        time.sleep(random.uniform(0.3, 0.8))
                    rows.append(row)
                    new_count += 1
                    print("  [ok] {} | {} | {} | {}".format(row["title"], row["salary_text"], row["company"], row["city"]))
                time.sleep(args.delay)

    write_csv(args.out, rows, FIELDS)
    print("== 完成: 总行数 {}（本次新增 {}）, 输出 -> {} ==".format(len(rows), new_count, args.out))


if __name__ == "__main__":
    main()