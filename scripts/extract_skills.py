#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
技能词抽取脚本（仅标准库）

从清洗后的岗位数据中, 基于内置技能词典抽取岗位技能:
  - 技能出现频次（按岗位数统计）与占比
  - 技能类别归属
  - 技能共现关系（同一岗位描述中同时出现的技能对, 用于图谱连线）
输出 JSON 供图谱生成与市场报告使用。

用法:
  python3 scripts/extract_skills.py --input data/cleaned_jobs.csv --out data/skills_stats.json
  python3 scripts/extract_skills.py --input data/cleaned_jobs.csv --out data/skills_stats.json --top-n 40

词典扩展: 修改下方 SKILLS 列表（name=规范名, aliases=匹配别名, cat=类别）,
详细规则见 references/skill-lexicon.md
"""
import argparse
import csv
import json
import os
import re
import time
from itertools import combinations

# ---------------- 技能词典（AI算法工程师方向） ----------------
SKILLS = [
    # 编程语言
    {"name": "Python", "cat": "编程语言", "aliases": ["python"]},
    {"name": "C/C++", "cat": "编程语言", "aliases": ["c++", "c/c++", "c语言", "c"]},
    {"name": "Java", "cat": "编程语言", "aliases": ["java"]},
    {"name": "Go", "cat": "编程语言", "aliases": ["go"]},
    {"name": "JavaScript/TS", "cat": "编程语言", "aliases": ["javascript", "typescript", "js", "ts"]},
    {"name": "SQL", "cat": "编程语言", "aliases": ["sql"]},
    {"name": "R", "cat": "编程语言", "aliases": ["r", "r语言"]},
    {"name": "MATLAB", "cat": "编程语言", "aliases": ["matlab"]},
    {"name": "Scala", "cat": "编程语言", "aliases": ["scala"]},
    {"name": "Rust", "cat": "编程语言", "aliases": ["rust"]},
    # 机器学习/深度学习
    {"name": "机器学习", "cat": "机器学习", "aliases": ["机器学习"]},
    {"name": "深度学习", "cat": "机器学习", "aliases": ["深度学习"]},
    {"name": "强化学习", "cat": "机器学习", "aliases": ["强化学习", "rl"]},
    {"name": "迁移学习", "cat": "机器学习", "aliases": ["迁移学习"]},
    {"name": "联邦学习", "cat": "机器学习", "aliases": ["联邦学习"]},
    {"name": "图神经网络", "cat": "机器学习", "aliases": ["图神经网络", "gnn"]},
    {"name": "特征工程", "cat": "机器学习", "aliases": ["特征工程"]},
    # 框架与工具
    {"name": "PyTorch", "cat": "框架与工具", "aliases": ["pytorch"]},
    {"name": "TensorFlow", "cat": "框架与工具", "aliases": ["tensorflow", "tf"]},
    {"name": "PaddlePaddle", "cat": "框架与工具", "aliases": ["paddlepaddle", "paddle"]},
    {"name": "Keras", "cat": "框架与工具", "aliases": ["keras"]},
    {"name": "scikit-learn", "cat": "框架与工具", "aliases": ["scikit-learn", "sklearn"]},
    {"name": "XGBoost", "cat": "框架与工具", "aliases": ["xgboost"]},
    {"name": "LightGBM", "cat": "框架与工具", "aliases": ["lightgbm", "lgbm"]},
    {"name": "ONNX", "cat": "框架与工具", "aliases": ["onnx"]},
    {"name": "TensorRT", "cat": "框架与工具", "aliases": ["tensorrt"]},
    {"name": "MindSpore", "cat": "框架与工具", "aliases": ["mindspore"]},
    {"name": "JAX", "cat": "框架与工具", "aliases": ["jax"]},
    {"name": "OpenCV", "cat": "框架与工具", "aliases": ["opencv"]},
    {"name": "CUDA", "cat": "框架与工具", "aliases": ["cuda"]},
    # 模型与算法方向
    {"name": "Transformer", "cat": "模型与算法方向", "aliases": ["transformer", "transformers"]},
    {"name": "BERT", "cat": "模型与算法方向", "aliases": ["bert"]},
    {"name": "大模型/LLM", "cat": "模型与算法方向", "aliases": ["大模型", "llm", "large language model", "gpt", "chatgpt"]},
    {"name": "RAG", "cat": "模型与算法方向", "aliases": ["rag", "检索增强"]},
    {"name": "微调/训练", "cat": "模型与算法方向", "aliases": ["微调", "fine-tune", "finetune", "lora", "sft"]},
    {"name": "Prompt工程", "cat": "模型与算法方向", "aliases": ["prompt", "提示词", "提示工程"]},
    {"name": "Agent/智能体", "cat": "模型与算法方向", "aliases": ["agent", "智能体"]},
    {"name": "多模态", "cat": "模型与算法方向", "aliases": ["多模态", "multimodal"]},
    {"name": "计算机视觉", "cat": "模型与算法方向", "aliases": ["计算机视觉", "cv"]},
    {"name": "目标检测", "cat": "模型与算法方向", "aliases": ["目标检测", "图像检测"]},
    {"name": "图像分割", "cat": "模型与算法方向", "aliases": ["图像分割", "语义分割", "实例分割"]},
    {"name": "OCR", "cat": "模型与算法方向", "aliases": ["ocr"]},
    {"name": "人脸识别", "cat": "模型与算法方向", "aliases": ["人脸识别"]},
    {"name": "自然语言处理", "cat": "模型与算法方向", "aliases": ["自然语言处理", "nlp"]},
    {"name": "语音识别", "cat": "模型与算法方向", "aliases": ["语音识别", "asr"]},
    {"name": "语音合成", "cat": "模型与算法方向", "aliases": ["语音合成", "tts"]},
    {"name": "推荐算法", "cat": "模型与算法方向", "aliases": ["推荐算法", "推荐系统", "推荐"]},
    {"name": "搜索算法", "cat": "模型与算法方向", "aliases": ["搜索算法", "搜索系统"]},
    {"name": "图算法", "cat": "模型与算法方向", "aliases": ["图算法"]},
    # 大数据与工程
    {"name": "Spark", "cat": "大数据与工程", "aliases": ["spark"]},
    {"name": "Flink", "cat": "大数据与工程", "aliases": ["flink"]},
    {"name": "Hadoop", "cat": "大数据与工程", "aliases": ["hadoop"]},
    {"name": "Hive", "cat": "大数据与工程", "aliases": ["hive"]},
    {"name": "Kafka", "cat": "大数据与工程", "aliases": ["kafka"]},
    {"name": "数据仓库", "cat": "大数据与工程", "aliases": ["数据仓库", "数仓", "warehouse"]},
    {"name": "分布式计算", "cat": "大数据与工程", "aliases": ["分布式", "并行计算"]},
    {"name": "高并发", "cat": "大数据与工程", "aliases": ["高并发", "高可用"]},
    {"name": "Docker", "cat": "大数据与工程", "aliases": ["docker"]},
    {"name": "Kubernetes", "cat": "大数据与工程", "aliases": ["kubernetes", "k8s", "容器化"]},
    {"name": "微服务", "cat": "大数据与工程", "aliases": ["微服务"]},
    {"name": "云平台", "cat": "大数据与工程", "aliases": ["云平台", "阿里云", "腾讯云", "华为云", "aws"]},
    # 数据库
    {"name": "MySQL", "cat": "数据库", "aliases": ["mysql"]},
    {"name": "Redis", "cat": "数据库", "aliases": ["redis"]},
    {"name": "Elasticsearch", "cat": "数据库", "aliases": ["elasticsearch", "es"]},
    {"name": "MongoDB", "cat": "数据库", "aliases": ["mongodb"]},
    # 工程化与部署
    {"name": "模型部署", "cat": "工程化与部署", "aliases": ["模型部署", "部署上线", "上线部署"]},
    {"name": "推理优化", "cat": "工程化与部署", "aliases": ["推理优化", "推理加速", "性能优化"]},
    {"name": "模型压缩", "cat": "工程化与部署", "aliases": ["模型压缩", "量化", "剪枝", "蒸馏"]},
    {"name": "Linux", "cat": "工程化与部署", "aliases": ["linux"]},
    {"name": "Shell", "cat": "工程化与部署", "aliases": ["shell"]},
    {"name": "Git", "cat": "工程化与部署", "aliases": ["git", "github"]},
    {"name": "CI/CD", "cat": "工程化与部署", "aliases": ["ci/cd", "cicd", "jenkins"]},
    # 数学基础
    {"name": "概率统计", "cat": "数学基础", "aliases": ["概率论", "概率统计", "统计学"]},
    {"name": "线性代数", "cat": "数学基础", "aliases": ["线性代数"]},
    {"name": "微积分", "cat": "数学基础", "aliases": ["微积分", "高等数学"]},
    {"name": "最优化", "cat": "数学基础", "aliases": ["最优化", "凸优化", "优化算法"]},
    # 领域知识
    {"name": "自动驾驶", "cat": "领域知识", "aliases": ["自动驾驶", "智能驾驶", "adas"]},
    {"name": "机器人", "cat": "领域知识", "aliases": ["机器人", "ros"]},
    {"name": "广告/CTR", "cat": "领域知识", "aliases": ["广告算法", "ctr"]},
    # 软技能
    {"name": "英语", "cat": "软技能", "aliases": ["英语", "英文", "cet"]},
    {"name": "沟通协作", "cat": "软技能", "aliases": ["沟通能力", "团队协作", "团队合作", "跨部门"]},
    {"name": "学习能力", "cat": "软技能", "aliases": ["学习能力", "快速学习"]},
    {"name": "责任心/自驱", "cat": "软技能", "aliases": ["责任心", "自驱", "自驱力"]},
    {"name": "项目管理", "cat": "软技能", "aliases": ["项目管理", "pmp"]},
]


def build_matchers():
    matchers = []
    for s in SKILLS:
        for al in s["aliases"]:
            a = al.strip().lower()
            if not a:
                continue
            if re.fullmatch(r"[a-z0-9+#]+", a):
                # 拉丁字母/数字类: 前后不能紧跟拉丁字母数字, 避免 "OCR" 误配 "C" 等
                pat = r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])"
            elif re.fullmatch(r"[a-z0-9+#.\- ]+", a):
                pat = r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])"
            else:
                pat = re.escape(a)
            matchers.append((s["name"], s["cat"], re.compile(pat)))
    return matchers


def job_text(row):
    parts = [row.get("title", ""), row.get("welfare", ""), row.get("description", "")]
    return " ".join(parts).lower()


def main():
    ap = argparse.ArgumentParser(description="技能词抽取与共现统计")
    ap.add_argument("--input", required=True, help="清洗后 CSV 路径")
    ap.add_argument("--out", default="data/skills_stats.json", help="输出 JSON 路径")
    ap.add_argument("--top-n", type=int, default=40, help="参与共现统计的高频技能数")
    ap.add_argument("--min-count", type=int, default=1, help="技能最低出现岗位数")
    args = ap.parse_args()

    rows = []
    with open(args.input, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r and (r.get("title") or "").strip():
                rows.append(r)

    matchers = build_matchers()
    # 技能 -> 命中的岗位集合
    skill_jobs = {}
    jobs_skills = []  # 每个岗位命中的技能名列表
    for row in rows:
        text = job_text(row)
        matched = set()
        for name, cat, pat in matchers:
            if pat.search(text):
                matched.add(name)
        if matched:
            jobs_skills.append(matched)
        for name in matched:
            skill_jobs.setdefault(name, set()).add(id(row))

    total = len(rows)
    skills = []
    for name, sset in skill_jobs.items():
        cnt = len(sset)
        if cnt < args.min_count:
            continue
        cat = next((s["cat"] for s in SKILLS if s["name"] == name), "其他")
        skills.append({"name": name, "category": cat, "count": cnt, "ratio": round(cnt / total, 4) if total else 0})
    skills.sort(key=lambda x: (-x["count"], x["name"]))

    # 共现: 仅统计高频技能之间
    top_names = {s["name"] for s in skills[:args.top_n]}
    pair_counts = {}
    for matched in jobs_skills:
        inter = sorted(matched & top_names)
        if len(inter) < 2:
            continue
        for a, b in combinations(inter, 2):
            key = (a, b)
            pair_counts[key] = pair_counts.get(key, 0) + 1

    top_pairs = [
        {"a": a, "b": b, "count": c}
        for (a, b), c in sorted(pair_counts.items(), key=lambda x: -x[1])
    ]

    # 类别聚合
    categories = {}
    for s in skills:
        c = s["category"]
        categories.setdefault(c, {"skills": 0, "total_mentions": 0})
        categories[c]["skills"] += 1
        categories[c]["total_mentions"] += s["count"]

    out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_jobs": total,
        "lexicon_size": len(SKILLS),
        "skills": skills,
        "top_pairs": top_pairs,
        "categories": dict(sorted(categories.items(), key=lambda x: -x[1]["total_mentions"])),
    }

    d = os.path.dirname(os.path.abspath(args.out))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("== 技能抽取完成 ==")
    print("  岗位总数: {}".format(total))
    print("  命中技能种类: {}（词典共 {} 项）".format(len(skills), len(SKILLS)))
    print("  Top10 技能:")
    for s in skills[:10]:
        print("    - {} [{}]: {} 个岗位 ({:.1%})".format(s["name"], s["category"], s["count"], s["ratio"]))
    print("  共现对: {} 对".format(len(top_pairs)))
    print("  输出 -> {}".format(args.out))


if __name__ == "__main__":
    main()