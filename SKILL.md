---
name: job-market-insight
description: 采集智联招聘与前程无忧上AI算法工程师岗位的近期招聘信息，保存CSV并清洗数据，生成交互式技能图谱与市场洞察报告。当用户需要分析岗位技能要求、薪资或城市需求时必须使用此技能。
---

# AI算法工程师岗位市场洞察（Job Market Insight）

## 任务目标
- 本 Skill 用于: 采集"AI算法工程师"等岗位的近期招聘信息, 完成 采集 → 清洗 → 技能图谱 → 市场洞察 全流程
- 能力:
  - 多平台采集（智联招聘为主源, 前程无忧为补充源）
  - CSV 存储与数据清洗（跨平台去重、薪资/经验/学历/城市数值化与标准化）
  - 技能词抽取与共现分析
  - 交互式技能图谱（HTML/ECharts）与市场洞察报告（Markdown）
- 触发: 用户提到"AI算法工程师招聘信息"、"岗位技能图谱"、"技能要求分析"、"薪资分布"、"城市需求"、职业规划调研等表达时使用

## 前置准备
- 运行环境: Linux + Python 3.8+（脚本仅使用 Python 标准库, 无需 pip 安装任何包）
- 无需登录、无需 API Key
- 网络: 可访问 zhaopin.com 与 51job.com
- 采集遵守平台 robots 规则与请求限速（脚本已内置随机延时）

## 操作步骤

> 以下 SOP 由智能体驱动执行; 脚本仅提供采集/清洗/统计等基础能力, 参数决策、失败容错、报告撰写均由智能体完成。

### 步骤1: 确认采集参数（智能体）
- 与用户确认: 关键词（默认 "AI算法工程师"）、城市（默认 北京,上海,深圳,杭州,广州）、页数（默认 2 页）、输出目录（默认当前工作目录下 data/）
- 向用户同步数据源现状: 智联招聘稳定可用（主源）; 前程无忧反爬较严（补充源, 失败可降级, 不影响主流程）

### 步骤2: 采集智联招聘（调用脚本）
```bash
python3 scripts/fetch_zhaopin.py --keyword "AI算法工程师" --cities 北京,上海,深圳,杭州,广州 --pages 2 --out data/raw_zhaopin.csv
```
- 默认抓取岗位详情职位描述（--with-detail, 较慢但技能抽取更有料）; 快速抓列表可加 --no-detail
- 多关键词用分号分隔, 如 --keyword "AI算法工程师;算法工程师;人工智能算法"
- 产出: data/raw_zhaopin.csv（原始字段, 未清洗）

### 步骤3: 采集前程无忧（调用脚本）
```bash
python3 scripts/fetch_51job.py --keyword "AI算法工程师" --cities 北京,上海,深圳,杭州,广州 --pages 2 --out data/raw_51job.csv
```
- 容错: 若脚本输出被反爬拦截的提示, 如实告知用户; 可仅用智联数据继续流程; 若用户提供 acw_sc__v2 Cookie 则加 --cookie 重试
- 产出: data/raw_51job.csv

### 步骤4: 清洗合并数据（调用脚本）
```bash
python3 scripts/clean_data.py --input "data/raw_zhaopin.csv,data/raw_51job.csv" --out data/cleaned_jobs.csv
```
- 脚本完成: 字段补齐、按岗位标题筛选目标岗位、跨平台去重（标题+公司+城市）、薪资→月薪区间数值化、经验/学历/城市标准化
- 智能体阅读 data/cleaning_report.json, 向用户汇报清洗结果（原始条数 / 去重数 / 保留数 / 薪资未解析数）

### 步骤5: 抽取技能词（调用脚本）
```bash
python3 scripts/extract_skills.py --input data/cleaned_jobs.csv --out data/skills_stats.json
```
- 产出: 技能出现频次（岗位数占比）、技能类别、技能共现对
- 如需扩充词典: 修改脚本内 SKILLS 词典, 规则见 references/skill-lexicon.md

### 步骤6: 生成图谱与市场统计（调用脚本）
```bash
python3 scripts/build_graph.py --jobs data/cleaned_jobs.csv --skills data/skills_stats.json --out data/skill_graph.html
```
- 产出: data/skill_graph.html（ECharts 交互式技能图谱: 节点=技能热度, 连线=技能共现, 颜色=类别）+ data/market_stats.json（城市/薪资/学历/经验/公司分布）

### 步骤7: 撰写市场洞察报告（智能体）
- 读取 data/market_stats.json 与 data/skills_stats.json
- 撰写 data/market_report.md: 数据概览、城市需求分布、薪资分析（含城市差异）、学历/经验门槛、技能热度 TopN、学习建议
- 向用户同步核心结论（不要直接抛出整份文件）

## 资源索引

### 脚本工具
- **[scripts/fetch_zhaopin.py](scripts/fetch_zhaopin.py)**: 智联招聘岗位采集（主数据源）。执行步骤2时调用; 接口详见 references/data-sources.md
- **[scripts/fetch_51job.py](scripts/fetch_51job.py)**: 前程无忧岗位采集（补充数据源）。执行步骤3时调用; 反爬拦截时按提示处理
- **[scripts/clean_data.py](scripts/clean_data.py)**: 合并、清洗、去重、字段标准化。执行步骤4时调用
- **[scripts/extract_skills.py](scripts/extract_skills.py)**: 技能词抽取与共现统计。执行步骤5时调用
- **[scripts/build_graph.py](scripts/build_graph.py)**: 生成交互式技能图谱 HTML 与市场统计 JSON。执行步骤6时调用

### 参考文档
- **[references/data-sources.md](references/data-sources.md)**: 数据源接口参数、城市代码表、字段映射、反爬与故障排查。当平台接口异常、返回空数据或需要调整城市代码时读取
- **[references/skill-lexicon.md](references/skill-lexicon.md)**: 技能词典结构与扩展方法。当需要补充技能词、调整抽取规则时读取

## 注意事项
- **采集合规**: 仅采集公开展示的岗位信息; 控制请求频率（脚本已内置延时）, 不对平台服务器造成压力; 数据仅用于个人学习与研究, 禁止转售或用于不正当竞争
- **数据源容错**: 智联为主、51job为辅; 任一平台失败时如实告知用户并降级继续, 不中断整体流程
- **接口变动**: 平台接口或城市代码可能调整; 出现异常时按 references/data-sources.md 的故障排查指南处理
- **脚本职责**: 脚本只做基础能力（采集/清洗/统计）; 是否采集、参数选择、失败处理、报告撰写由智能体负责
- **输出位置**: 默认输出到当前工作目录下的 data/ 子目录, 可通过各脚本 --out 参数调整