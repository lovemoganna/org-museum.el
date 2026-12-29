---
name: interactive-knowledge-engineering
description: 扫描 Org Museum 全库并筛选教学候选，设计 V2 变量、关系、过程、决策实验或复核既有 V1 SQL 实验。用于从正文提取可验证命题、生成受限声明、构造反例并验收真实发布页面。
---

# Interactive Knowledge Engineering

先读目标 Org 的完整小节、上游知识单元和已有案例，再读引擎 tools/museum_pipeline.py 的 LABS、parse_lab 和 resources/labs/runtime.js。对照实际发布工作流锁定的引擎版本。只在隔离分支改动，未经明确授权不得切换生产引擎、合并或部署。

## 是否值得交互

写出一句可证伪的预测、一项可以单独改变的输入、读者能观察的输出和一条错误直觉。若静态例子足以回答，或实验不能使错误直觉暴露，保留正文。禁止为了动效添加控件。V1 仅用注册 ID。V2 复用已有叶子标题的 CUSTOM_ID，区分大小写，首字符英文字母，其余限英文字母、数字与连字符，共不超过 64 字符。

## 从任意文章筛选并起草 V2

### 自动生成和复核

语义提取的证据见 plan.json 中的 models。每条记录保留路径、章节行号、锚点和约束。仅支持明确的平行「条件则动作」分支、单个纯字面量 VALUES 查询、列明去重口径的共享关系和带费用的期初期末对账式。每条命题都要核对原段落中的例外。没有可靠条件或缺少锚点时转人工。

SQL 仅静态识别 COUNT、SUM、AVG、MIN/MAX、WEIGHTED_AVG、MEDIAN、RANK 和 DENSE_RANK 的受限形状。不得执行源块。仅 AVG 与 WEIGHTED_AVG 可起草数值实验。average 保留空值，核对非空和及非空行数。shared 用账户与设备的二元记录生成去重无序对。balance 用同口径整数核算推算期末和差额。运行 draft 时用 --engine 指定带有 tools/lesson_shared.py 的引擎根。

新类型需要对应版本的发布器与运行时。提交内容评审前核对生产引擎版本，禁止单独上线不兼容的声明。旧实验、过期规则与语义冲突不得静默改写。

在包含 `tools/lesson_factory.py` 的引擎仓库中运行。需要 Git、Python 3.10+、Emacs、Playwright 与 Chromium。参数为本地知识库根目录和独立的新输出目录。Windows 未将 Emacs 加入 PATH 时，用 `--emacs` 指定程序。可设置 `MUSEUM_TEST_CHROMIUM` 指向本地 Chromium。

```sh
python -X utf8 tools/lesson_factory.py plan ../org-notes output/triage
python -X utf8 tools/lesson_factory.py run ../org-notes output/trial
python -X utf8 tools/lesson_factory.py check ../org-notes output/trial
```

plan 只扫描和起草。run 从已提交的本地知识源创建两个独立副本，按发布器原流程导出、比对并操作网页。只读取有稳定锚点、没有现有实验的叶子小节。支持连续编号的「步骤／操作／产出」等三列表格与「判断分支：条件时，动作；条件时，动作。」格式。流程的第二步暂停是教学假设。决策题取前两个分支对照，保留全部选项。遇到历史规则、反例、并行流程、结构不清等情形转人工。其余题型仍用下面的 draft 工作流。

检查 plan.json 中的来源和假设、after 目录中的预览、review.patch 和 status.json。BLOCKED 禁止采用，PLAN_ONLY 仅为候选，REVIEW_REQUIRED 表示技术检查通过但仍待内容审核。人工确认问题可迁移、反例确有教学价值并核对专业范围。在单独的 review.json 中填写 review-template.json 的 approved 与 reason，保留版本、页面、补丁和候选清单。禁止替审阅者填写同意。运行 `check ../org-notes output/trial --review review.json` 后，仅 READY_FOR_PR 可以提交评审。状态文件由本地工具写入，不是身份认证或合并授权。每次复核都重新验证版本和浏览器结果。不得把试验构建目录直接上线，也不要将临时副本或审批文件提交仓库。

在引擎根执行，工具只向标准输出写结果，默认不改文章。安装目录运行时将脚本路径替换为实际位置，用 --engine 指定可信引擎根。先对照源文件复查候选，关键词只用于排序，评分不代表学习增益。法规与现实案例需要另核来源和适用范围。

```sh
python -X utf8 skills/interactive-knowledge-engineering/lessons.py scan ../org-notes
python -X utf8 skills/interactive-knowledge-engineering/lessons.py scan ../org-notes --json
python -X utf8 skills/interactive-knowledge-engineering/lessons.py draft lesson.json
python -X utf8 skills/interactive-knowledge-engineering/lessons.py draft decision.json --paired
```

对照原章抽取对象、变量、约束和待预测的结果，将下列结构保存为 UTF-8 JSON。只接受有证据支撑的对照操作。所有标签和问题限 100 个可打印字符，禁用尖括号。

```json
{"v":2,"unit":"sql-agg-008","kind":"variable","question":"加权平均值能达到 17 吗？","data":{"terms":[["甲",10,1],["乙",20,3]],"threshold":17}}
```

- variable 用 2 至 8 项，依次为标签、整数值 0 至 100、整数权重 1 至 100。阈值 0 至 100。检查加权总和、权重和、均值是否达到阈值。
- relation 用 nodes 如 [["A","账户","本币"],["X","交易","十元"],["Y","交易","五元"]]，edges 如 [["A","发生","X"],["A","发生","Y"]]，unique 是布尔值。2 至 12 个节点，1 至 16 条有向边。只演示出边数约束。
- process 用 steps 如 [["读取",true],["检查",false],["发布",true]]，2 至 12 步，在首个失败条件前暂停。
- decision 用 facts 事实列表、options 选项列表、answer 从 0 开始的答案下标、evidence 证据解释、condition 适用条件。必须在顶层另给 counter 对象，包含变化的 facts、answer、evidence 和 condition，保持选项不变。重写问题以兼容两种情境，不得只改答案。机器只能检查结构与答案索引，正确性须独立复核。

draft 输出两条经过发布器验证的替代声明。第一条为基准，第二条为反例，绝不能同时粘贴到同一节。若没有形成对照，重新构造数据或保留静态解释。手算两组结果并在浏览器复现差异后，只选一条作为独立行放在对应小节末段之前，空一行后以普通段落说明初始结果和反例。保留全部原文、身份、链接与锚点。若发布器未支持 V2，不得绕过验证。

## V1 建模

1. 指出每行代表什么、主键、可变字段、分组边界、空值与比较规则。用最少的虚构记录，禁止真实凭据、外部数据、主动 HTML、脚本、SQL 声明和远程资源。
2. 选下面一行。独立手算 expected，逐行说明理由，再交独立 SQL 查询核对。不能从被测函数拷贝预期值。

|单元与类型|输入与规则|输出列与反例|
|---|---|---|
|SQL-WIN-009 rank|scores 每行 [id,score]，ASC 或 DESC|[id,score,row_number,rank,dense_rank]。分数按规则、同分按 ID 升序。仅 ROW_NUMBER 加第二排序键。测试首位并列、两组并列和反向排序。|
|SQL-JOIN-002 join|orders 每行 [id,k,amount]，tags 每行 [id,k]，LEFT 或 INNER|[order_id,amount,tag_id] 按两个 ID 升序。让重复和缺失恰好抵消，再逐笔对账。两个 null 不相等匹配。|
|M03 mean|accounts 每行 [id,currency,balance]，GT|[id,currency,balance,avg_balance,above] 按 ID 升序。单户、等于、改币种各验证一次。未舍入均值严格比较，above 为 0 或 1。|

3. 单表 1 至 12 行，ID 为表内唯一大写英文字母。分数、金额和余额是 0 至 999999 整数，键为 1 至 999999 整数或 null。币种限 USDT 和 USDC。
4. 保留原始 WIKI_ID、标题、CUSTOM_ID、Chunk ID、链接和正文。只在已有叶子标题下维护一条独立行的声明，紧随标题的属性抽屉内必须有小写单元 ID。声明之后留空行，写一段即使禁用脚本也能读懂的样本、结论和反例，作为本节末段。已有声明直接更新。
5. 以下为语法最小例。交付应包含默认、边界和反例，最多八组。名称唯一，限 1 至 32 个字母、数字、汉字、空格、下划线或短横线。JSON 上限 16384 字符。

```org
#+MUSEUM_LAB: {"v":1,"kind":"mean","unit":"M03","cases":[{"name":"单账户","data":{"accounts":[["A","USDC",50]]},"rule":"GT","expected":[["A","USDC",50,50,0]]}]}

A 是唯一的 USDC 账户。余额 50 等于本组均值。把余额改为 100，仍然没有账户超过均值。
```

## 同一题切换证据

仅决策题支持 `--paired`。优先只改一项事实，保持问题、选项及其他条件相同。输出一条含 counter 的声明，基准与反例都必须通过发布器校验。先在两种情境下分别作答，再切回原情境并重置，确认未提前泄露第二题答案。禁用脚本时两组事实和参考判断应可独立阅读。没有证据支持判断改变时保留单题。

## 验收

按 LABS.md 从 Org 构建。运行 validate、独立计算、Worker 反例和导出页面差分。打开真实 HTML，先预测再改一个变量，核对推演、SQLite 实际值、错误 SQL、重置和无脚本回退。验证 320 CSS 像素、深浅主题与普通文章。遇到不一致时保留最小失败样本，修正后重跑。交付原文差异、预览、测试证据及未通过项。不得把验算、局部预览或模拟结果称为生产验证。
