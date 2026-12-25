#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
职友集(jobui.com)岗位采集脚本（仅标准库）

接口: https://www.jobui.com/jobs?jobKw={关键词}&cityKw={城市}
说明:
  - 补充数据源(聚合站), 列表卡片自带: 职位名/经验/学历/薪资/公司/行业/规模/简介/发布日期
  - 不含完整岗位JD描述(description 为公司简介), 如需完整描述请使用智联招聘数据
  - 详情页(/job/{id}/)为中转JS跳转无法直取; 站点有轻量频控, 失败自动重试
用法:
  python scripts/fetch_jobui.py --keyword "AI算法工程师;算法工程师" --cities 北京,上海,深圳,杭州,广州,成都,武汉,南京,西安,苏州 --out data/raw_jobui.csv
"""
import argparse
import csv
import datetime
import io
import gzip
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

LIST_URL = "https://www.jobui.com/jobs"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

FIELDS = [
    "job_id", "title", "company", "city", "district", "salary_text",
    "salary_min", "salary_max", "salary_months", "experience",
    "exp_min", "exp_max", "degree", "industry", "company_size",
    "welfare", "description", "publish_date", "source", "url", "search_keyword",
]


def clean_text(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


def parse_salary(text):
    """'20000-30000'/'20-40k·14薪' -> (min_str,max_str,months)"""
    t = clean_text(text)
    months = 0
    m = re.search(r"[·x×*](\d{1,2})薪", t)
    if m:
        months = int(m.group(1))
        t = re.sub(r"\s*[·x×*]\d{1,2}薪.*$", "", t).strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*[-~～至]{1,2}\s*(\d+(?:\.\d+)?)\s*([kKwW万千]|元/月)?$", t)
    if not m:
        return "", "", months
    lo, hi = float(m.group(1)), float(m.group(2))
    unit = (m.group(3) or "").lower()
    factor = {"k": 1000.0, "千": 1000.0, "w": 10000.0, "万": 10000.0}.get(unit, 1.0)
    return str(int(lo * factor)), str(int(hi * factor)), months


def split_cards(html):
    """按完整 <div class='c-job-list'> 起点(标签开头, 避免截取到属性中间)切分卡片"""
    positions = [m.start() for m in re.finditer(r'<div\s+class="c-job-list"', html)]
    cards = []
    for i, p in enumerate(positions):
        end = positions[i + 1] if i + 1 < len(positions) else min(len(html), p + 6000)
        cards.append(html[p:end])
    return cards


def parse_exp(text):
    """'3-5年'/'不限经验'/'应届毕业生' -> experience 字符串 + (min,max) 年限"""
    t = clean_text(text)
    lo = hi = ""
    m = re.match(r"^(\d+)\s*-\s*(\d+)\s*年", t)
    if m:
        lo, hi = m.group(1), m.group(2)
    else:
        m2 = re.match(r"^(\d+)\s*年", t)
        if m2:
            lo = m2.group(1)
    return t, lo, hi


def parse_card(card_html, keyword, city_default):
    """
    基于语义 class / title 属性解析单张职位卡片:
      <a class="job-name" href="/job/{id}/"><h3>标题</h3></a>
      <span title="工作经验要求：xx"><span>xx</span></span>
      <span title="学历要求：xx"><span>xx</span></span>
      <span title="工资：20000-30000"><span class="job-pay-text">...</span></span>
      <a class="job-company-name" href="/company/{cid}/jobs/">公司名</a>
      <span class="job-desc">{热度}万人次浏览 / {行业} / {规模}</span>
      <span class="job-desc fwb">{公司一句话简介}</span>
      <div class="job-add-date">2026-06-24</div>
    """
    body = re.sub(r"<script.*?</script>", "", card_html, flags=re.S)

    # --- job_id + title ---
    m_name = re.search(
        r'<a[^>]*class="job-name"[^>]*href="/job/(\d+)/"[^>]*>(?:\s|\S)*?<h3>(.*?)</h3>',
        body, re.S)
    job_id, title = ("", "")
    if m_name:
        job_id, title = m_name.group(1), clean_text(m_name.group(2))
    else:
        m_h = re.search(r'<h3>(.*?)</h3>', body, re.S)
        if m_h:
            title = clean_text(m_h.group(1))

    # --- 经验 / 学历 / 工资 (优先title属性锚点) ---
    m_exp = re.search(r'title="[^"]*(?:经验|工作年限)[^"]*[:：]\s*([^"]+?)"', body)
    exp_raw = m_exp.group(1) if m_exp else ""
    if not exp_raw:
        m_e2 = re.search(r'<span[^>]*>([^<>]*(?:经验|年)[^<>]*)</span>', body)
        exp_raw = m_e2.group(1) if m_e2 else ""
    experience, exp_min, exp_max = parse_exp(exp_raw)

    m_edu = re.search(r'title="[^"]*学历[^"]*[:：]\s*([^"]+?)"', body)
    degree = clean_text(m_edu.group(1)) if m_edu else ""

    m_pay = re.search(r'title="工?资[^"]*[:：]\s*([^"]+?)"', body) or \
            re.search(r'class="job-pay-text"[^>]*>([^<]+)</span>', body)
    salary_text = clean_text(m_pay.group(1)) if m_pay else ""
    smin, smax, smonths = parse_salary(salary_text)

    # --- 公司 ---
    m_comp = re.search(r'class="job-company-name"[^>]*>([^<]+)<', body)
    company = clean_text(m_comp.group(1)) if m_comp else ""

    # --- 热度/行业/规模 混合行: 'N万人次浏览 / 行业A/B/C / 规模' ---
    industry, company_size = "", ""
    m_row = re.search(
        r'([\d.]+万?人次浏览)\s*/\s*(.+?)\s*/\s*(\d+(?:-\d+)?人[以上下]?(?:-{1,2}\d+人)?)',
        clean_text(body))
    if m_row:
        industry = clean_text(re.sub(r"<[^>]+>", "", m_row.group(2)))
        company_size = clean_text(m_row.group(3))

    # --- 一句话简介 (非JD) ---
    m_sum = re.search(r'class="job-desc[^"]*\bfwb\b[^"]*"[^>]*>([^<]+)</span>', body)
    summary = clean_text(m_sum.group(1)) if m_sum else ""

    # --- 发布日期: 绝对日期优先, 相对时间兜底 ---
    publish_date = ""
    m_date = re.search(r'class="job-add-date"[^>]*>\s*(\d{4}-\d{1,2}-\d{1,2})', body)
    if m_date:
        publish_date = m_date.group(1)
    else:
        m_ago = re.search(r'>\s*((?:\d+\s*(?:分钟|小时|天|周|个月)|今天|昨天)[^<]{0,6}前?)\s*<', body)
        if m_ago:
            today = datetime.date.today()
            t = clean_text(m_ago.group(1))
            md = re.match(r"^(\d+)\s*(分钟|小时|天|周|个月)", t)
            if md:
                n = int(md.group(1)); unit = md.group(2)
                days = 0 if unit in ("分钟", "小时") else (
                    n if unit == "天" else n * 7 if unit == "周" else n * 30)
                publish_date = (today - datetime.timedelta(days=days)).isoformat()
            elif t.startswith("今天"):
                publish_date = today.isoformat()
            elif t.startswith("昨天"):
                publish_date = (today - datetime.timedelta(days=1)).isoformat()

    url = "https://www.jobui.com/job/{}/".format(job_id) if job_id else ""
    return {
        "job_id": job_id,
        "title": title,
        "company": company,
        "city": city_default,
        "district": "",
        "salary_text": salary_text,
        "salary_min": smin,
        "salary_max": smax,
        "salary_months": smonths,
        "experience": experience,
        "exp_min": exp_min,
        "exp_max": exp_max,
        "degree": degree,
        "industry": industry,
        "company_size": company_size,
        "welfare": "",
        "description": summary,   # 注意: 为公司一句话简介, 非完整JD
        "publish_date": publish_date,
        "source": "jobui",
        "url": url,
        "search_keyword": keyword,
    }


def load_existing(path):
    rows = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r:
                    rows.append(r)
    return rows


def write_csv(path, rows):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def main():
    ap = argparse.ArgumentParser(description="职友集(jobui)岗位采集")
    ap.add_argument("--keyword", default="AI算法工程师", help="搜索关键词, 分号分隔多个")
    ap.add_argument("--cities", default="北京,上海,深圳,杭州,广州",
                    help="城市列表, 逗号分隔")
    ap.add_argument("--delay", type=float, default=5.0,
                    help="基础请求间隔秒数(站点按请求次数滑动限流, 建议>=5)")
    ap.add_argument("--retries", type=int, default=3, help="每城市空响应重试次数")
    ap.add_argument("--max-backoff", type=float, default=120.0,
                    help="单次重试的最大等待秒数")
    ap.add_argument("--out", default="data/raw_jobui.csv", help="输出CSV路径")
    args = ap.parse_args()

    keywords = [k for k in (s.strip() for s in args.keyword.split(";")) if k]
    cities = [c for c in (s.strip() for s in args.cities.split(",")) if c]

    rows = load_existing(args.out)
    seen = {(r.get("job_id", ""), r.get("url", "")) for r in rows}
    new_count = 0
    # 全局冷却: 连续空响应达到阈值则长休眠(站点按请求次数滑动限流)
    consec_empty = 0
    COOL_DOWN_EMPTY = 4
    COOL_DOWN_SECS = 100.0

    print("== 职友集(jobui)采集开始 ==")

    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
            return raw.decode("utf-8", errors="ignore")

    for kw in keywords:
        for city in cities:
            u = "{}?jobKw={}&cityKw={}".format(LIST_URL, urllib.parse.quote(kw), urllib.parse.quote(city))
            ok, page_cards = False, []
            for attempt in range(1, args.retries + 1):
                try:
                    html = get(u)
                except Exception as e:
                    print("[失败] kw={} city={} try{}: {}".format(kw, city, attempt, e), file=sys.stderr)
                    time.sleep(min(args.delay * (2 ** attempt) + random.uniform(0, 2), args.max_backoff))
                    continue
                page_cards = split_cards(html)
                if page_cards:
                    ok = True
                    break
                print("[空] kw={} city={} try{} 疑似频控".format(kw, city, attempt), file=sys.stderr)
                time.sleep(min(args.delay * (2 ** attempt) + random.uniform(0, 2), args.max_backoff))
            if not ok:
                print("[跳过] kw={} city={}".format(kw, city), file=sys.stderr)
                consec_empty += 1
                if consec_empty >= COOL_DOWN_EMPTY:
                    cool = COOL_DOWN_SECS + random.uniform(0, 20)
                    print("[冷却] 连续{}组空响应, 休眠{:.0f}s".format(consec_empty, cool), file=sys.stderr)
                    time.sleep(cool)
                    consec_empty = 0
                continue
            consec_empty = 0
            for cd in page_cards:
                row = parse_card(cd, kw, city)
                if not row["job_id"] and not row["title"]:
                    continue
                key = (row["job_id"], row["url"])
                if key in seen:
                    continue
                seen.add(key)
                rows.append(row)
                new_count += 1
                print("  [ok] {} | {} | {} | {} | {}".format(
                    row["title"], row["salary_text"], row["degree"], row["company"], row["city"]))
            # 增量落盘: 每个城市结束立即保存, 中断不丢已采数据
            write_csv(args.out, rows)
            time.sleep(args.delay + random.uniform(0, 2.0))

    write_csv(args.out, rows)
    print("== 完成: 总行数 {}（本次新增 {}）, 输出 -> {} ==".format(len(rows), new_count, args.out))


if __name__ == "__main__":
    main()
