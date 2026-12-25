#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
招聘数据清洗脚本（仅标准库）

功能:
  - 合并多个平台的原始 CSV（智联 zhaopin / 前程无忧 51job）
  - 字段补齐与标准化: 城市、学历、经验、薪资数值化（统一为月薪区间, 单位: 元）
  - 按岗位标题筛选目标岗位（默认保留算法/AI 相关岗位, 可用 --no-filter 关闭）
  - 跨平台去重（岗位标题 + 公司 + 城市; 有 job_id 时先按 job_id 去重）
  - 输出清洗后 CSV + 清洗报告 JSON

用法:
  python3 scripts/clean_data.py --input "data/raw_zhaopin.csv,data/raw_51job.csv" --out data/cleaned_jobs.csv
  python3 scripts/clean_data.py --input "data/raw_*.csv" --out data/cleaned_jobs.csv
"""
import argparse
import csv
import glob
import json
import os
import re
from collections import Counter

FIELDS = [
    "job_id", "title", "company", "city", "district", "salary_text",
    "salary_min", "salary_max", "experience",
    "exp_min", "exp_max", "degree", "industry", "company_size",
    "description", "publish_date", "source", "url", "search_keyword",
]

# 目标岗位标题关键词（中文子串 / 英文单词正则均可命中）
TITLE_KEYWORDS = [
    "算法", "AI", "人工智能", "机器学习", "深度学习", "大模型", "LLM", "NLP",
    "自然语言", "计算机视觉", "CV", "推荐", "搜索算法", "语音", "多模态",
    "数据挖掘", "智能", "模型", "Agent",
]
TITLE_LATIN_RE = re.compile(
    r"\b(ai|llm|nlp|cv|agent)\b", re.I)

DEGREE_MAP = {
    "博士": "博士", "硕士": "硕士", "研究生": "硕士", "本科": "本科",
    "大专": "大专", "专科": "大专", "中专": "中专", "中技": "中专",
    "高中": "高中", "不限": "不限", "其他": "其他",
}


def clean_text(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


def normalize_city(v):
    t = clean_text(v)
    t = re.split(r"[-·—]", t)[0].strip()
    if t.endswith("市"):
        t = t[:-1]
    return t


def parse_salary(text):
    """将薪资文本解析为 (月薪下限, 月薪上限, 月数), 无法解析返回 None。单位统一为 元/月。"""
    t = re.sub(r"\s+", "", (text or "").strip())
    if not t or "面议" in t:
        return None
    months = None
    m = re.search(r"(\d+)\s*薪", t)
    if m:
        months = int(m.group(1))
    per_day = ("/天" in t or "日薪" in t or "/日" in t)
    per_year = ("/年" in t or "年薪" in t)
    rg = re.search(r"([\d.]+)\s*[-~～至到]\s*([\d.]+)", t)
    if rg:
        lo, hi = float(rg.group(1)), float(rg.group(2))
    else:
        sg = re.search(r"([\d.]+)", t)
        if not sg:
            return None
        lo = hi = float(sg.group(1))
    if per_day:
        lo, hi = lo * 21.75, hi * 21.75  # 日薪按 21.75 个工作日折算月薪
    elif "万" in t:
        factor = 10000 / 12.0 if per_year else 10000.0
        lo, hi = lo * factor, hi * factor
    elif "千" in t:
        lo, hi = lo * 1000.0, hi * 1000.0
    else:
        lo, hi = lo * 1000.0, hi * 1000.0  # 默认 K 为单位
    return int(round(lo)), int(round(hi)), months


def parse_experience(text):
    t = clean_text(text)
    if not t or "不限" in t or "应届" in t or "在校" in t:
        return 0, 0
    m = re.search(r"(\d+)\s*[-~]\s*(\d+)\s*年", t)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+)\s*年以内", t)
    if m:
        return 0, int(m.group(1))
    m = re.search(r"(\d+)\s*年以上", t)
    if m:
        return int(m.group(1)), None
    m = re.search(r"(\d+)\s*年", t)
    if m:
        return int(m.group(1)), int(m.group(1)) + 1
    return None, None


def normalize_degree(text):
    t = clean_text(text)
    if not t:
        return ""
    for k, v in DEGREE_MAP.items():
        if k in t:
            return v
    return t


def title_ok(title):
    t = title or ""
    if TITLE_LATIN_RE.search(t):
        return True
    return any(k in t for k in TITLE_KEYWORDS)


_FULL2HALF = {0xFF01 + i: 0x21 + i for i in range(94)}


def normalize_title(s):
    """岗位名规范化: 全角转半角/去空白与'/'类分隔符/统一大写,
    仅消除书写差异(如 ai算法工程师 == AI/算法工程师), 不放宽语义"""
    t = str(s or "").translate(_FULL2HALF)
    t = re.sub(r"[\s/／·・]+", "", t)
    return t.upper()


# 放宽口径(A/B组)职能词黑名单: 岗位名剩余部分出现即视为其他职能岗, 不纳入
# 注意: 不含"开发/研发"(B组白名单职能词)
TITLE_BAD_RE = re.compile(
    r"算法|模型|AGENT|智能|实施|测试|运维|售前|支持|专员|架构|平台"
    r"|前端|后端|全栈|软件|系统|落地|交付|推广|运营|设计|场景|集成|专家"
    r"|助理|推进|执行|嵌入式|解决方案|顾问|培训|管理|服务|数字化|大数据"
    r"|分析|信息|IT|技术")
TITLE_SENIOR_RE = re.compile(r"^(高级|中级|资深|初级|实习)?")


def title_ok_strict(row):
    """口径(用户选定 A+B 组放宽):
    1) 严格同名: 岗位名规范化后与搜索词完全一致(如 AI应用工程师)
    2) A组: 本名+装饰后缀(编号/城市/福利/届别/公司名), 剩余部分不含职能词
    3) B组: [高级/中级/资深/初级/实习]?AI应用 开头 + 含"工程师" + 含"开发/研发"
    其余(算法/大模型/智能体/平台/全栈/售前/Java类等变体)一律不纳入"""
    kw = normalize_title(row.get("search_keyword"))
    if not kw:
        return title_ok(row.get("title"))  # 无搜索词来源时回退宽泛规则
    t = normalize_title(row.get("title"))
    if t == kw:
        return True
    if kw in t:  # A组: 本名+装饰后缀
        rest = t.replace(kw, "")
        return not TITLE_BAD_RE.search(rest)
    # B组: AI应用 开头 + 开发/研发 职能词
    front = kw[:-3] if kw.endswith("工程师") else kw  # "AI应用工程师" -> "AI应用"
    core = TITLE_SENIOR_RE.sub("", t, count=1)
    if front and core.startswith(front) and "工程师" in t \
            and ("开发" in t or "研发" in t):
        return not TITLE_BAD_RE.search(t)
    return False


def enrich(row):
    """在原行基础上生成标准化字段（不修改原值, 便于审计）"""
    out = dict(row)
    for k in FIELDS:
        out.setdefault(k, "")
    out["city"] = normalize_city(row.get("city"))
    sal = parse_salary(row.get("salary_text"))
    out["salary_min"], out["salary_max"], out["salary_months"] = (sal if sal else ("", "", ""))
    exp = parse_experience(row.get("experience"))
    out["exp_min"], out["exp_max"] = (exp if exp else ("", ""))
    out["degree"] = normalize_degree(row.get("degree"))
    return out


def read_csvs(paths):
    rows = []
    for p in paths:
        with open(p, "r", encoding="utf-8-sig", newline="") as f:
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


def dedup(rows):
    """先按 job_id 去重, 再按 (标题,公司,城市) 去重"""
    seen_id = set()
    no_dup = []
    for r in rows:
        jid = str(r.get("job_id", "") or "")
        if jid and jid in seen_id:
            continue
        if jid:
            seen_id.add(jid)
        no_dup.append(r)
    seen_key = set()
    result = []
    for r in sorted(no_dup, key=lambda x: str(x.get("publish_date", "")), reverse=True):
        key = (r.get("title", "").strip(), r.get("company", "").strip(), r.get("city", "").strip())
        if key in seen_key:
            continue
        seen_key.add(key)
        result.append(r)
    return result


def main():
    ap = argparse.ArgumentParser(description="招聘数据清洗")
    ap.add_argument("--input", required=True, help="输入原始 CSV（逗号分隔多个, 或使用通配符）")
    ap.add_argument("--out", default="data/cleaned_jobs.csv", help="输出清洗后 CSV")
    ap.add_argument("--report", default="", help="清洗报告 JSON 路径（默认与 --out 同目录）")
    ap.add_argument("--no-filter", action="store_true", help="关闭标题筛选（保留全部岗位）")
    args = ap.parse_args()

    paths = []
    for part in args.input.split(","):
        part = part.strip()
        if not part:
            continue
        if any(ch in part for ch in "*?"):
            paths.extend(glob.glob(part))
        else:
            paths.append(part)
    paths = sorted(set(paths))
    if not paths:
        print("[错误] 未找到任何输入文件: {}".format(args.input), file=sys.stderr)
        raise SystemExit(2)

    report = {
        "input_files": paths,
        "raw_rows": 0,
        "dropped_missing": 0,
        "dropped_title_filter": 0,
        "dropped_dup": 0,
        "kept": 0,
        "salary_unparsed": 0,
        "degree_counts": {},
        "city_counts": {},
    }

    rows = read_csvs(paths)
    report["raw_rows"] = len(rows)

    # 1. 缺失核心字段剔除
    valid = []
    for r in rows:
        if not clean_text(r.get("title")) or not clean_text(r.get("company")):
            report["dropped_missing"] += 1
            continue
        valid.append(r)

    # 2. 标题筛选
    if not args.no_filter:
        before = len(valid)
        valid = [r for r in valid if title_ok_strict(r)]
        report["dropped_title_filter"] = before - len(valid)

    # 3. 字段标准化
    enriched = [enrich(r) for r in valid]

    # 4. 去重
    before = len(enriched)
    enriched = dedup(enriched)
    report["dropped_dup"] = before - len(enriched)
    report["kept"] = len(enriched)

    # 5. 统计
    unparsed = 0
    for r in enriched:
        if r.get("salary_text") and not r.get("salary_min"):
            unparsed += 1
        deg = r.get("degree") or "未知"
        report["degree_counts"][deg] = report["degree_counts"].get(deg, 0) + 1
        city = r.get("city") or "未知"
        report["city_counts"][city] = report["city_counts"].get(city, 0) + 1
    report["salary_unparsed"] = unparsed
    report["degree_counts"] = dict(sorted(report["degree_counts"].items(), key=lambda x: -x[1]))
    report["city_counts"] = dict(sorted(report["city_counts"].items(), key=lambda x: -x[1]))

    write_csv(args.out, enriched, FIELDS)

    report_path = args.report or os.path.join(
        os.path.dirname(os.path.abspath(args.out)) or ".", "cleaning_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("== 清洗完成 ==")
    print("  原始行数: {}".format(report["raw_rows"]))
    print("  剔除(缺标题/公司): {}".format(report["dropped_missing"]))
    print("  剔除(标题筛选): {}".format(report["dropped_title_filter"]))
    print("  剔除(去重): {}".format(report["dropped_dup"]))
    print("  保留: {}".format(report["kept"]))
    print("  薪资未解析: {}".format(report["salary_unparsed"]))
    print("  输出 -> {} | 报告 -> {}".format(args.out, report_path))


if __name__ == "__main__":
    main()