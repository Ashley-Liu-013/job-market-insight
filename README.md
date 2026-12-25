# job-market-insight — AI 岗位招聘数据采集与洞察

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python Version](https://img.shields.io/badge/Python-3.8%2B-green.svg)](https://www.python.org/)
[![Dependency](https://img.shields.io/badge/Dependencies-Zero%20(Standard%20Library)-brightgreen.svg)](README.md)

聚焦于 **「AI应用工程师 / AI岗位」** 的招聘市场全链路数据采集与分析体系：**数据采集 → 结构化清洗 → 技能图谱抽取 → 趋势洞察 → API/Web数据分发**。

✨ **核心亮点**：
- **零第三方依赖（Pure Standard Library）**：所有核心脚本仅基于 Python 3.8+ 原生标准库（`urllib`、`json`、`csv`、`re` 等），无需 `pip install` 任何库，任意机器开箱即用。
- **端到端自动化调度**：支持 Windows 定时任务（Task Scheduler）与 Linux/macOS `crontab` 每日静默跑批、自动归档与网络自愈重试。
- **高洁净度清洗规则**：薪资区间标准化（月薪元）、经验/学历归一化、严谨的职位口径过滤（去除非核心变体）。

---

## 目录

- [一、业务与数据流水线架构](#一业务与数据流水线架构)
- [二、目录结构规范](#二目录结构规范)
- [三、快速开始](#三快速开始)
- [四、定时自动采集](#四定时自动采集)
- [五、数据规范说明](#五数据规范说明)
- [六、主流招聘平台状态跟踪](#六主流招聘平台状态跟踪)
- [七、数据对接与 Web 消费](#七数据对接与-web-消费)
- [开源协议](#开源协议)

---

## 一、业务与数据流水线架构

```mermaid
flowchart TD
    A1[智联招聘 API 采集<br/>fetch_zhaopin.py] -->|原始数据| B[多源清洗 & 归一化<br/>clean_data.py]
    A2[职友集 聚合采集<br/>fetch_jobui.py] -->|补充数据| B
    
    B --> C1[(结构化清洗数据<br/>cleaned_jobs.csv)]
    B --> C2[(每日快照归档<br/>data/archive/)]
    
    C1 --> D1[技能抽取 & 图谱构建<br/>extract_skills.py / build_graph.py]
    C1 --> D2[Web JSON 导出<br/>export_json.py]
    
    D1 --> E1[技能热度 & 共现关系图]
    D2 --> E2[前端消费 / Web 展示 API]
```

---

## 二、目录结构规范

```
job-market-insight/
├── LICENSE                     # MIT 开源协议
├── README.md                   # 项目说明文档
├── SKILL.md                    # 需求规格与 SOP 手册
├── scripts/
│   ├── fetch_zhaopin.py        # 智联招聘采集（主力数据源，含完整岗位职责/要求描述）
│   ├── fetch_jobui.py          # 职友集采集（补充源，薪资/学历/经验/行业）
│   ├── clean_data.py           # 多源合并清洗、薪资归一化与去重
│   ├── extract_skills.py       # 技能关键词抽取与频次统计
│   ├── build_graph.py          # 技能共现图谱网络构建
│   ├── export_json.py          # 导出标准 JSON 供 Web 端消费
│   ├── api_server.py           # 轻量原生 HTTP API 服务
│   ├── run_all.py              # 一键全流程流水线入口
│   ├── run_scheduled.bat       # Windows 自动化调度批处理入口（相对路径自适应）
│   └── reinstall_task.ps1      # 注册/更新 Windows 系统定时任务
├── references/                 # 规则字典与平台调研
│   ├── data-sources.md         # 各平台反爬现状与参数调研
│   └── skill-lexicon.md        # AI 核心技能与专业词库
├── data/                       # 数据产出目录（部分大文件受 .gitignore 保护）
│   ├── sample_cleaned_jobs.csv # 清洗数据示例（用于快速预览与无爬虫调试）
│   ├── sample_jobs_latest.json # 导出的 JSON 示例
│   └── archive/                # 历史每日归档快照
└── logs/                       # 自动化任务调度执行日志
```

---

## 三、快速开始

### 1. 环境准备
仅需安装 Python 3.8 或更高版本即可，无需安装额外依赖：
```bash
python --version
```

### 2. 运行单步采集与处理
```bash
# 智联招聘数据采集（含完整JD，按关键词和城市）
python scripts/fetch_zhaopin.py --keyword "AI应用工程师" --cities "北京,上海,深圳,杭州" --pages 2 --out data/raw_zhaopin.csv

# 职友集补充源采集（按频率限制，建议 delay>=5s）
python scripts/fetch_jobui.py --keyword "AI应用工程师" --cities "北京,上海" --delay 5 --out data/raw_jobui.csv

# 多源合并与规则清洗
python scripts/clean_data.py --input "data/raw_zhaopin.csv,data/raw_jobui.csv" --out data/cleaned_jobs.csv

# 提取技能频次与图谱
python scripts/extract_skills.py --input data/cleaned_jobs.csv
python scripts/build_graph.py
```

### 3. 一键流水线（推荐）
直接运行全流程流水线，自动完成：采集 → 清洗 → 快照归档 → 导出 JSON：
```bash
python scripts/run_all.py
```

---

## 四、定时自动采集

系统针对无人值守自动化场景进行了防休眠、断网重试、日志轮转适配。

### 方式 A：Windows 系统计划任务（推荐）
在 PowerShell（管理员）下直接运行配置脚本：
```powershell
powershell -ExecutionPolicy Bypass -File scripts/reinstall_task.ps1
```
*该脚本会自动获取当前项目路径并注册每日凌晨 02:00 静默唤醒执行。*

### 方式 B：Linux / macOS (Crontab)
编辑定时任务：
```bash
crontab -e
```
添加每天凌晨 02:00 执行任务（请替换为实际绝对路径）：
```cron
0 2 * * * cd /path/to/job-market-insight && /usr/bin/python3 scripts/run_all.py >> logs/cron_run.log 2>&1
```

---

## 五、数据规范说明

清洗后的数据统一输出至 `cleaned_jobs.csv`，字段包含标准 19 项元数据：

| 字段名 | 类型 | 说明 |
|---|---|---|
| `job_id` / `url` | String | 岗位唯一标识与原文直链 |
| `title` / `company` | String | 岗位名称与企业全称 |
| `city` / `district` | String | 所在城市与行政区县 |
| `salary_text` | String | 原始抓取薪资文本（如 `15k-25k·14薪`） |
| `salary_min` / `salary_max` | Integer | 标准化计算后的**月薪区间（元/月）** |
| `experience` | String | 经验年限原始要求 |
| `exp_min` / `exp_max` | Integer | 数值化经验下限与上限（年） |
| `degree` | String | 归一化学历门槛（大专/本科/硕士/博士等） |
| `industry` / `company_size` | String | 公司所属行业与规模规模分级 |
| `description` | Text | **岗位职责与任职要求全文（JD）** |
| `publish_date` | String | 岗位发布日期（`YYYY-MM-DD`） |
| `source` | String | 数据源标识（`zhaopin` / `jobui`） |
| `search_keyword` | String | 触发检索的原始关键词 |

---

## 六、主流招聘平台状态跟踪

基于实际采集对抗测试（持续跟踪维护）：

| 招聘平台 | 采集状态 | 采集策略与说明 |
|:---|:---:|:---|
| **智联招聘** | ✅ 稳定可用 | 列表接口内嵌完整岗位描述；无需繁琐鉴权登录；**主力核心源**。 |
| **职友集** | ⚠️ 频控限制 | 聚合跳转平台，无完整 JD；高频易触发滑动验证，采用每日单次低频采集。 |
| 前程无忧 / 猎聘 | ❌ 不建议 | WAF 指纹拦截严格 / 页面重定向严重，标准库请求拦截率高。 |
| BOSS直聘 / 拉勾 | ❌ 不建议 | 全站人机验证、动态反爬加密 Token 护城河较高。 |

---

## 七、数据对接与 Web 消费

若需将清洗分析好的岗位数据向自建展示网站同步：

```bash
# 执行流水线时指定目标 Web 目录，将自动同步导出 jobs_latest.json
python scripts/run_all.py --web-dir "../my-web-frontend/data"
```

前端消费示例（原生 JavaScript）：
```javascript
fetch('./data/jobs_latest.json')
  .then(res => res.json())
  .then(data => {
    console.log(`更新时间: ${data.updated_at}, 共收录岗位: ${data.count}`);
    console.table(data.jobs.slice(0, 5));
  });
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源发布，欢迎交流与 PR。
