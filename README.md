# 西综 306 考研复习知识库

基于 Obsidian 构建的临床医学综合能力（西医 / 306）考研知识库，涵盖五大学科讲义笔记、按系统归类的真题与模拟卷全景库，以及可供 AI 工具直接检索调用的结构化历年真题数据库（5,442 题，覆盖 33 年真题）。

## 目录结构

| 目录 / 文件 | 说明 |
| :--- | :--- |
| `00_索引.md` | 全库总索引入口（五大学科专题与核心串联笔记导航） |
| `生理学/`、`生物化学/`、`病理学/`、`内科学/`、`外科学/` | 五大学科分章节讲义与复习笔记（Markdown / Canvas） |
| `真题全景库/` | 2012–2026 跨学科按系统归类的真题全景速刷库（含考频看板、B 型题易混对、病例组三件套） |
| `模拟卷全景库/` | 按系统归类的四套模拟卷与错题筛选清单 |
| `历年真题库/` | 结构化历年真题 JSON、SQLite 主库及考点/考频/疾病命题模板索引 |
| `笔记/` | 跨学科系统串联、诊断决策树与高频词条卡 |
| `阶段考试/`、`回做/`、`复习工作台/`、`词汇表/` | 阶段模考、错题回做、复习题组与医学英语词汇 |
| `工具脚本/` | 笔记清洗、格式修复与完整性校验脚本 |

## 历年真题库数据说明（供 AI / 脚本检索）

核心结构化数据位于 `历年真题库/`：

- **`question_bank.json`**（5,442 题）：顶层 `data` 按 `question_id`（如 `1994-A-1`）索引，每条记录包含 `question_id`、`year`、`subject`、`chapter`、`question_type`、`stem`、`options`、`answer`、`explanation`、`knowledge_points`、`topic`。
- **`xizong306.db`**（SQLite 主库）：
  - `questions`（5,442 行）：完整真题表，含 `question_id`、`year`、`question_number`、`question_type`、`subject`、`chapter`、`stem`、`options_json`、`answer`、`explanation`、`knowledge_points_json`、`has_image`。
  - `questions_fts`（FTS5 全文检索表）：支持对 `stem`、`options_json`、`explanation`、`subject` 高速关键词检索。
  - `exam_stats`（33 行）：按年份汇总题量与解析覆盖率。
- **辅助索引 JSON**：
  - `zt_topic_frequency.json`（专题考频）、`point_frequency.json`（考点频次）、`exam_points.json`（考点题型与真题示例）、`disease_templates.json`（疾病高频临床线索模板）、`high_yield_index.json`（高频考点索引）、`knowledge_index.json`（知识检索索引）。

## 协议

本仓库采用根目录 [`LICENSE`](LICENSE) 中声明的开源协议。
