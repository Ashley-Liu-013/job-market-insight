#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
技能图谱与市场洞察生成脚本（仅标准库）

读取清洗后的岗位数据与技能统计, 生成:
  1) 交互式技能图谱 HTML（ECharts 力导向图: 节点大小=技能热度, 连线=技能共现, 颜色=类别）
  2) 市场洞察统计 JSON（城市分布、薪资（含分城市中位数）、学历/经验、公司分布、技能热度 TopN）

用法:
  python3 scripts/build_graph.py --jobs data/cleaned_jobs.csv --skills data/skills_stats.json --out data/skill_graph.html
  python3 scripts/build_graph.py --jobs data/cleaned_jobs.csv --skills data/skills_stats.json --out data/skill_graph.html --top-n 40 --max-pairs 80
"""
import argparse
import csv
import json
import os
import statistics
from collections import Counter

PALETTE = [
    "#5470c6", "#91cc75", "#fac858", "#ee6666", "#73c0de",
    "#3ba272", "#fc8452", "#9a60b4", "#ea7ccc", "#5b8ff9",
    "#61ddaa", "#f6bd16", "#7262fd", "#78d3f8", "#9661bc",
]

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@TITLE@@</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
  body { font-family: "PingFang SC","Microsoft YaHei",sans-serif; margin: 0; background: #f7f8fa; color: #333; }
  .header { background: #fff; padding: 20px 32px; border-bottom: 1px solid #e6e8eb; }
  .header h1 { margin: 0; font-size: 22px; }
  .header .sub { color: #888; font-size: 13px; margin-top: 6px; }
  #chart { width: 100%; height: 700px; background: #fff; }
  .panel { display: flex; flex-wrap: wrap; gap: 16px; padding: 20px 32px; }
  .card { background: #fff; border: 1px solid #e6e8eb; border-radius: 8px; padding: 14px 18px; min-width: 260px; flex: 1; }
  .card h3 { margin: 0 0 10px; font-size: 15px; }
  table { border-collapse: collapse; width: 100%; font-size: 13px; }
  td, th { padding: 5px 8px; border-bottom: 1px solid #f0f0f0; text-align: left; }
  th { color: #999; font-weight: normal; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .legend { font-size: 12px; color: #666; padding: 0 32px 10px; }
</style>
</head>
<body>
<div class="header">
  <h1>@@TITLE@@</h1>
  <div class="sub">@@SUBTITLE@@</div>
</div>
<div class="legend">提示: 拖动可展开/收缩节点; 节点大小 = 岗位提及热度; 连线粗细 = 技能共现强度; 悬停查看详情。</div>
<div id="chart"></div>
<div class="panel" id="stats"></div>
<script>
var GRAPH = @@GRAPH_JSON@@;
var STATS = @@STATS_JSON@@;

var chart = echarts.init(document.getElementById('chart'));
var option = {
  title: { show: false },
  tooltip: {},
  legend: { data: GRAPH.categories.map(function(c){ return c.name; }), top: 8, type: 'scroll' },
  animationDuration: 800,
  series: [{
    type: 'graph',
    layout: 'force',
    roam: true,
    draggable: true,
    data: GRAPH.nodes,
    links: GRAPH.links,
    categories: GRAPH.categories,
    force: { repulsion: 320, edgeLength: [40, 110], gravity: 0.08 },
    label: { show: true, position: 'right', fontSize: 11, formatter: function(p){ return p.data.name; } },
    emphasis: { focus: 'adjacency', lineStyle: { width: 2 } },
    lineStyle: { color: '#ccc', curveness: 0.08, opacity: 0.6 },
    edgeSymbol: ['none', 'arrow'],
    edgeSymbolSize: 4,
    itemStyle: { borderColor: '#fff', borderWidth: 1 }
  }]
};
chart.setOption(option);
window.addEventListener('resize', function(){ chart.resize(); });

// 统计面板
function table(title, headers, rows) {
  var html = '<div class="card"><h3>' + title + '</h3><table><thead><tr>';
  headers.forEach(function(h){ html += '<th>' + h + '</th>'; });
  html += '</tr></thead><tbody>';
  rows.forEach(function(r){
    html += '<tr>';
    r.forEach(function(c, i){ html += '<td class="' + (i > 0 ? 'num' : '') + '">' + c + '</td>'; });
    html += '</tr>';
  });
  html += '</tbody></table></div>';
  return html;
}
var panel = '';
panel += table('技能热度 Top10', ['技能', '提及岗位数', '占比'], STATS.top_skills.map(function(s){
  return [s.name, s.count, (s.ratio * 100).toFixed(1) + '%'];
}));
panel += table('城市岗位分布', ['城市', '岗位数'], STATS.city_distribution.map(function(c){ return [c.city, c.count]; }));
panel += table('分城市薪资中位数(月薪·元)', ['城市', '中位下限', '中位上限', '样本'], STATS.city_salary.map(function(c){
  return [c.city, c.median_min, c.median_max, c.n];
}));
panel += table('学历要求分布', ['学历', '岗位数'], STATS.degree_distribution.map(function(d){ return [d.degree, d.count]; }));
panel += table('经验要求分布(年)', ['经验', '岗位数'], STATS.experience_distribution.map(function(e){ return [e.bucket, e.count]; }));
panel += table('热门招聘公司 Top10', ['公司', '岗位数'], STATS.top_companies.map(function(c){ return [c.company, c.count]; }));
document.getElementById('stats').innerHTML = panel;
</script>
</body>
</html>"""


def median(vals):
    vals = [v for v in vals if v is not None and v > 0]
    if not vals:
        return None
    return int(statistics.median(vals))


def int_or_none(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def load_jobs(path):
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r:
                rows.append(r)
    return rows


def build_stats(rows, skills_data):
    s_min = []
    s_max = []
    city_counts = Counter()
    city_sal = {}
    degree_counts = Counter()
    exp_counts = Counter({"应届/不限": 0, "1-3年": 0, "3-5年": 0, "5-10年": 0, "10年以上": 0})
    company_counts = Counter()
    size_counts = Counter()
    source_counts = Counter()
    dates = []

    for r in rows:
        city = (r.get("city") or "未知").strip()
        city_counts[city] += 1
        source_counts[(r.get("source") or "unknown").strip()] += 1
        lo = int_or_none(r.get("salary_min"))
        hi = int_or_none(r.get("salary_max"))
        if lo and hi:
            s_min.append(lo)
            s_max.append(hi)
            city_sal.setdefault(city, []).append((lo, hi))
        deg = (r.get("degree") or "未知").strip()
        degree_counts[deg] += 1
        emin = int_or_none(r.get("exp_min"))
        if emin is None:
            bucket = "应届/不限"
        elif emin <= 0:
            bucket = "应届/不限"
        elif emin <= 1:
            bucket = "1-3年"
        elif emin <= 3:
            bucket = "3-5年"
        elif emin <= 5:
            bucket = "5-10年"
        else:
            bucket = "10年以上"
        exp_counts[bucket] += 1
        company = (r.get("company") or "未知").strip()
        company_counts[company] += 1
        size = (r.get("company_size") or "未知").strip()
        size_counts[size] += 1
        d = (r.get("publish_date") or "").strip()
        if d:
            dates.append(d)

    city_salary = []
    for city, pairs in city_sal.items():
        los = [p[0] for p in pairs]
        his = [p[1] for p in pairs]
        if len(pairs) >= 3:
            city_salary.append({
                "city": city,
                "median_min": median(los),
                "median_max": median(his),
                "n": len(pairs),
            })
    city_salary.sort(key=lambda x: x.get("median_max") or 0, reverse=True)

    overall = {
        "median_min": median(s_min),
        "median_max": median(s_max),
        "mean_max": int(statistics.mean(s_max)) if s_max else None,
        "p75_max": int(statistics.quantiles(s_max, n=4)[2]) if len(s_max) >= 4 else None,
        "sample": len(s_max),
    }

    top_skills = [s for s in (skills_data.get("skills") or [])][:30]

    return {
        "total_jobs": len(rows),
        "sources": dict(source_counts.most_common()),
        "city_distribution": [{"city": c, "count": n} for c, n in city_counts.most_common(12)],
        "city_salary": city_salary,
        "salary_overall": overall,
        "degree_distribution": [{"degree": d, "count": n} for d, n in degree_counts.most_common(10)],
        "experience_distribution": [{"bucket": b, "count": exp_counts[b]} for b in
                                    ["应届/不限", "1-3年", "3-5年", "5-10年", "10年以上"]],
        "company_size_distribution": [{"size": s, "count": n} for s, n in size_counts.most_common(8)],
        "top_companies": [{"company": c, "count": n} for c, n in company_counts.most_common(10)],
        "top_skills": top_skills,
        "publish_range": {"earliest": min(dates[:2000]) if dates else "", "latest": max(dates[:2000]) if dates else ""},
    }


def build_graph_data(skills_data, top_n, max_pairs):
    skills = [s for s in (skills_data.get("skills") or []) if s["count"] >= 1][:top_n]
    cat_order = list(skills_data.get("categories", {}).keys())
    cat_index = {c: i for i, c in enumerate(cat_order)}
    max_count = max((s["count"] for s in skills), default=1)

    nodes = []
    for s in skills:
        cat = s.get("category", "其他")
        idx = cat_index.get(cat, 0) % len(PALETTE)
        nodes.append({
            "name": s["name"],
            "value": s["count"],
            "symbolSize": 10 + 34 * (s["count"] / max_count) ** 0.6,
            "category": idx,
            "itemStyle": {"color": PALETTE[idx]},
            "tooltip": {"formatter": "{{b}}<br/>提及岗位数: {{c}}<br/>占比: {:.1%}".format(s["ratio"])},
        })

    name_set = {s["name"] for s in skills}
    pairs = [p for p in (skills_data.get("top_pairs") or []) if p["a"] in name_set and p["b"] in name_set][:max_pairs]
    max_pair = max((p["count"] for p in pairs), default=1)
    links = []
    for p in pairs:
        links.append({
            "source": p["a"],
            "target": p["b"],
            "value": p["count"],
            "lineStyle": {"width": 1 + 5 * (p["count"] / max_pair)},
        })

    categories = [{"name": c} for c in cat_order]
    return {"nodes": nodes, "links": links, "categories": categories}


def main():
    ap = argparse.ArgumentParser(description="技能图谱与市场洞察生成")
    ap.add_argument("--jobs", required=True, help="清洗后岗位 CSV")
    ap.add_argument("--skills", required=True, help="技能统计 JSON（extract_skills.py 输出）")
    ap.add_argument("--out", default="data/skill_graph.html", help="输出 HTML 路径")
    ap.add_argument("--stats-out", default="", help="市场统计 JSON 路径")
    ap.add_argument("--top-n", type=int, default=40, help="图谱节点数量（Top 技能数）")
    ap.add_argument("--max-pairs", type=int, default=80, help="图谱连线数量（Top 共现对）")
    args = ap.parse_args()

    with open(args.skills, "r", encoding="utf-8") as f:
        skills_data = json.load(f)
    rows = load_jobs(args.jobs)

    stats = build_stats(rows, skills_data)
    graph = build_graph_data(skills_data, args.top_n, args.max_pairs)

    title = "AI算法工程师 · 岗位技能图谱"
    subtitle = ("样本 {} 个岗位 | 技能图例: 节点大小=热度, 连线=共现 | 生成时间: {} | "
                "数据来源: {}".format(stats["total_jobs"], skills_data.get("generated_at", ""),
                                      "、".join(stats["sources"].keys())))
    html = (HTML_TEMPLATE
            .replace("@@TITLE@@", title)
            .replace("@@SUBTITLE@@", subtitle)
            .replace("@@GRAPH_JSON@@", json.dumps(graph, ensure_ascii=False))
            .replace("@@STATS_JSON@@", json.dumps(stats, ensure_ascii=False)))

    d = os.path.dirname(os.path.abspath(args.out))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)

    stats_path = args.stats_out or os.path.join(d or ".", "market_stats.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print("== 图谱与统计生成完成 ==")
    print("  节点(技能) {} 个, 连线(共现) {} 条".format(len(graph["nodes"]), len(graph["links"])))
    print("  岗位总数: {}".format(stats["total_jobs"]))
    print("  月薪中位区间(元): {} - {}".format(stats["salary_overall"]["median_min"],
                                               stats["salary_overall"]["median_max"]))
    print("  输出 -> {} | 统计 -> {}".format(args.out, stats_path))


if __name__ == "__main__":
    main()