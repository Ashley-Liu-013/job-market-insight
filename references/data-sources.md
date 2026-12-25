# 招聘数据源说明

## 目录
1. 概览
2. 数据源对比与选型理由
3. 智联招聘接口详解
4. 前程无忧(51job)接口详解
5. 公共 CSV 字段(Schema)
6. 合规边界
7. 故障排查指南

## 概览
本文档说明 `job-market-insight` 技能依赖的招聘数据源：接口地址、请求参数、响应字段、城市代码与常见故障处理。当采集脚本返回异常或需要新增城市时，先查阅本文件。

## 数据源对比与选型理由
| 平台 | 状态 | 采集方式 | 是否需要登录 | 稳定性 |
|------|------|----------|--------------|--------|
| 智联招聘 | ✅ 主数据源 | POST 搜索接口 `fe-api.zhaopin.com/c/i/search/positions` | 否 | 高（无需 Cookie） |
| 前程无忧 51job | ⚠️ 补充数据源 | GET 搜索接口 `we.51job.com/api/job/search-pc` | 否（但可能受阿里云盾反爬） | 中（需容错） |
| BOSS直聘 | ❌ 不作默认源 | 内部接口需登录 Cookie + Chrome CDP | 是 | 低（反爬极严、易触发验证码） |
| 拉勾网 | ❌ 已排除 | — | — | 2026年5月起破产停运, 数据源失效 |

选型原则：默认链路（智联）零登录、零依赖即可跑通全流程；51job 作为第二数据源丰富覆盖面；两者任一失败都可降级，不影响整体产出。

## 智联招聘接口详解

### 列表接口
- URL: `https://fe-api.zhaopin.com/c/i/search/positions`
- 方法: POST, `Content-Type: application/json`
- 查询字符串参数：
  - `_v`：版本号, 形如 `0.xxxxx` 的随机浮点串
  - `x-zp-page-request-id`：`毫秒时间戳-6位随机数`
  - `x-zp-client-id`：固定 client id（脚本中已内置, 如失效需从页面 Network 重新抓取）
- 请求头（关键）：
  - `Origin: https://www.zhaopin.com`
  - `Referer: https://www.zhaopin.com/`
  - `x-zp-page-code: 4019`
  - `x-zp-platform: 13`
  - `x-zp-business-system: 1`
- 请求体 JSON：
  ```json
  {
    "S_SOU_FULL_INDEX": "AI算法工程师",
    "S_SOU_WORK_CITY": "530",
    "order": 4,
    "pageIndex": 1,
    "pageSize": 30,
    "anonymous": 1,
    "eventScenario": "pcSearchedSouSearch",
    "platform": 13,
    "version": "0.0.0"
  }
  ```
- 响应结构: `code`(200=成功) → `data.list[]`
  - 常用字段: `jobId`, `name`(职位名), `companyName`, `workCity`, `salary60`(如 "30-50K·15薪" / "面议"), `workingExp`, `education`, `companySize`, `issueDate`, `positionURL`, `welfareLabel`

### 详情接口（尽力而为）
- URL: `https://fe-api.zhaopin.com/c/i/job/detail/{jobId}`（带 `_v`、`x-zp-client-id`）
- 用于补全职位描述（`jobDetail` 等字段）；失败时描述为空，不影响列表数据

### 城市代码表（智联）
| 城市 | 代码 | 城市 | 代码 |
|------|------|------|------|
| 全国 | 489 | 杭州 | 653 |
| 北京 | 530 | 苏州 | 639 |
| 上海 | 538 | 成都 | 801 |
| 广州 | 763 | 武汉 | 736 |
| 深圳 | 765 | 南京 | 635 |

> ⚠️ 城市代码可能随平台调整。若某城市返回空, 用 `--city-codes "城市:代码"` 覆盖；获取新代码：打开智联招聘搜索页, F12 -> Network, 查看搜索请求 payload 中的 `S_SOU_WORK_CITY` 值。

## 前程无忧(51job)接口详解

### 搜索接口
- URL: `https://we.51job.com/api/job/search-pc`
- 方法: GET
- 查询参数:
  - `api_key=51job`
  - `timestamp`：当前整点秒数
  - `keyword`：搜索关键词
  - `searchType=2`（关键词搜索）
  - `jobArea`：城市编码（见下表）
  - `jobArea2`：二级区域（可空）
  - `sortType=0`
  - `pageNum`、`pageSize`（建议 20/页）
- 响应: `resultbody.job.items[]`
  - 常用字段: `jobId`, `jobName`, `salary`(如 "1.5-2万/月"), `companyName`, `jobArea`(如 "上海-徐汇区"), `jobWelf`, `workYear`, `eduLevel`, `issueTime`, `jobUrl`, `jobInfo`(职位描述 HTML)

### 反爬说明（重要）
- 接口可能返回 acw_sc__v2 挑战（阿里云盾）。表现为：返回空列表且响应内含 `acw_sc__v2`/`verify`/`captcha` 字样，或直接 403。
- 处理方法（脚本已内置提示）：
  1. 降级：只使用智联数据继续全流程（推荐）
  2. 重试：Chrome 打开 `https://we.51job.com/pc/search`, F12 -> Network 复制 `acw_sc__v2=...` Cookie, 以 `--cookie "acw_sc__v2=xxx"` 重跑

### 城市编码表（51job）
| 城市 | jobArea | 城市 | jobArea |
|------|---------|------|---------|
| 北京 | 010000 | 杭州 | 080200 |
| 上海 | 020000 | 苏州 | 070300 |
| 广州 | 030200 | 成都 | 070100 |
| 深圳 | 040000 | 武汉 | 180200 |
| 南京 | 070200 | 西安 | 230300 |

> ⚠️ 编码规则为"省+市"组合码, 平台可能调整。覆盖方式：`--city-areas "上海:020000"`；获取新编码：浏览器打开 51job 搜索页, 切换城市后观察 Network 请求中的 `jobArea` 参数。

## 公共 CSV 字段(Schema)
采集脚本输出原始 CSV（字段超集），清洗脚本统一为以下 21 列：

| 字段 | 说明 | 字段 | 说明 |
|------|------|------|------|
| job_id | 岗位ID（去重用之一） | exp_min / exp_max | 经验年限区间（清洗后） |
| title | 岗位名称 | degree | 学历要求（标准化） |
| company | 公司名称 | industry | 行业/公司类型 |
| city | 城市（标准化） | company_size | 公司规模 |
| district | 区/商圈 | welfare | 福利标签（`\|` 分隔） |
| salary_text | 原始薪资文本 | description | 职位描述 |
| salary_min / salary_max | 月薪区间（元, 清洗后） | publish_date | 发布日期 |
| salary_months | 年薪月数（如 15 薪） | source | 来源平台 zhaopin/51job |
| experience | 原始经验文本 | url | 岗位链接 |
|  |  | search_keyword | 采集时的搜索关键词 |

## 合规边界
- 仅采集**公开展示**的岗位信息（岗位名、公司、薪资、JD 文本等），不采集求职者个人数据
- 控制请求频率：脚本已内置随机延时（智联约 1.2s/请求, 详情页 0.3-0.8s；51job 约 1.5s/请求），不要人为调小
- 遵守各平台 robots.txt 与用户协议；数据仅用于个人学习/研究，禁止转售或用于不正当竞争

## 故障排查指南
| 现象 | 可能原因 | 处理 |
|------|----------|------|
| 智联接口返回 code!=200 | 频率过高 / client-id 失效 | 增大 `--delay` 重试；更新 `--city-codes` 或脚本内 CLIENT_ID |
| 智联某城市返回空 | 城市代码失效 / 关键词无结果 | 检查 city 代码，换个关键词试 |
| 智联详情为空 | 详情接口字段结构变化 | 忽略（技能抽取仍可用标题+福利） |
| 51job 全部被拦截 | acw_sc__v2 反爬 | 按上文提供 Cookie 重试, 或降级只用智联 |
| CSV 字段与本文档不一致 | 脚本版本旧 / 平台字段变化 | 阅读脚本 FIELDS 常量，必要时更新解析逻辑 |