# AI算法工程师技能词典说明

## 目录
1. 概览
2. 词典结构与匹配规则
3. 技能分类表
4. 扩展指南
5. 示例

## 概览
`extract_skills.py` 内置一份面向 **AI 算法工程师** 岗位的技能词典（SKILLS），用于从岗位标题、福利标签、职位描述文本中抽取技能词，并统计其出现频次与共现关系。词典采用"规范名 + 别名列表 + 类别"的结构，支持中英文、大小写不敏感匹配。

## 词典结构与匹配规则
词典为列表，每项格式：
```python
{"name": "PyTorch", "cat": "框架与工具", "aliases": ["pytorch"]}
```
- `name`: 图谱中显示的规范名（唯一）
- `cat`: 技能类别（用于图谱配色与聚合统计）
- `aliases`: 匹配别名（匹配时全部转小写）

匹配规则（由脚本自动生成正则）：
| 别名类型 | 匹配方式 | 示例 |
|----------|----------|------|
| 纯拉丁字母/数字 2 字符以内 | 前后不能紧跟拉丁字母数字 | `C` 能匹配 "懂C语言", 不会误配 "OCR"; `Go` 不会误配 "Google" |
| 含 `+`/`#` 的拉丁别名 | 同上（前后边界） | `C++` 匹配 "熟悉C++开发" |
| 其他拉丁短语 | 词边界匹配 | `fine-tune`、`large language model` |
| 中文别名 | 子串匹配 | `大模型` 命中 "大模型训练经验" |

> 注意：整段文本会先小写化，因此 `PyTorch` 与 `pytorch` 均能命中；中文不受影响。

## 技能分类表
词典当前分类与主要条目（完整清单以 `scripts/extract_skills.py` 中 SKILLS 为准）：

| 类别 | 代表技能 |
|------|----------|
| 编程语言 | Python, C/C++, Java, Go, JavaScript/TS, SQL, R, MATLAB, Scala, Rust |
| 机器学习 | 机器学习, 深度学习, 强化学习, 迁移学习, 联邦学习, 图神经网络, 特征工程 |
| 框架与工具 | PyTorch, TensorFlow, PaddlePaddle, Keras, scikit-learn, XGBoost, LightGBM, ONNX, TensorRT, MindSpore, JAX, OpenCV, CUDA |
| 模型与算法方向 | Transformer, BERT, 大模型/LLM, RAG, 微调/训练, Prompt工程, Agent/智能体, 多模态, 计算机视觉, 目标检测, 图像分割, OCR, 人脸识别, 自然语言处理, 语音识别, 语音合成, 推荐算法, 搜索算法, 图算法 |
| 大数据与工程 | Spark, Flink, Hadoop, Hive, Kafka, 数据仓库, 分布式计算, 高并发, Docker, Kubernetes, 微服务, 云平台 |
| 数据库 | MySQL, Redis, Elasticsearch, MongoDB |
| 工程化与部署 | 模型部署, 推理优化, 模型压缩, Linux, Shell, Git, CI/CD |
| 数学基础 | 概率统计, 线性代数, 微积分, 最优化 |
| 领域知识 | 自动驾驶, 机器人, 广告/CTR |
| 软技能 | 英语, 沟通协作, 学习能力, 责任心/自驱, 项目管理 |

## 扩展指南
1. 打开 `scripts/extract_skills.py`, 在 `SKILLS` 列表追加条目
2. 遵循规则：
   - `aliases` 尽量覆盖常见写法（中英文、缩写、大小写）但避免过短误配
   - 单字母/双字母缩写（如 `es`、`ts`）需确认不会与常见英文单词冲突
   - 新类别直接写在 `cat` 字段即可, 图谱配色会自动分配
3. 修改后重新执行:
   ```bash
   python3 scripts/extract_skills.py --input data/cleaned_jobs.csv --out data/skills_stats.json
   python3 scripts/build_graph.py --jobs data/cleaned_jobs.csv --skills data/skills_stats.json --out data/skill_graph.html
   ```

## 示例
抽取与共现统计示意（脚本输出 JSON 结构）：
```json
{
  "total_jobs": 860,
  "skills": [
    {"name": "Python", "category": "编程语言", "count": 720, "ratio": 0.837},
    {"name": "深度学习", "category": "机器学习", "count": 540, "ratio": 0.628}
  ],
  "top_pairs": [
    {"a": "Python", "b": "PyTorch", "count": 410},
    {"a": "深度学习", "b": "大模型/LLM", "count": 260}
  ],
  "categories": {
    "编程语言": {"skills": 10, "total_mentions": 1800}
  }
}
```
- `count` = 提及该技能的岗位数；`ratio` = count / total_jobs
- `top_pairs` = 同一岗位描述中同时出现的技能对, 是图谱连线的数据来源