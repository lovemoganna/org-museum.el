---
name: interactive-knowledge-engineering
description: 为 Org Museum 现有 SQL-WIN-009、SQL-JOIN-002 和 M03 知识单元设计或审查可操作的 V1 实验。用于从正文提取可验证命题、生成受限声明、构造反例并验收真实发布页面。
---

# Interactive Knowledge Engineering

先读目标 Org 的完整小节、上游知识单元和已有案例，再读引擎 tools/museum_pipeline.py 的 LABS、parse_lab 和 resources/labs/runtime.js。对照实际发布工作流锁定的引擎版本。只在隔离分支改动，未经明确授权不得切换生产引擎、合并或部署。

## 是否值得交互

写出一句可证伪的预测、一项可以单独改变的输入、读者能观察的输出和一条错误直觉。若静态例子足以回答，或实验不能使错误直觉暴露，保留正文。禁止为了动效添加控件。未注册知识单元只反馈差距，不擅自复用错误 ID。

## 建模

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

## 验收

按 LABS.md 从 Org 构建。运行 validate、独立计算、Worker 反例和导出页面差分。打开真实 HTML，先预测再改一个变量，核对推演、SQLite 实际值、错误 SQL、重置和无脚本回退。验证 320 CSS 像素、深浅主题与普通文章。遇到不一致时保留最小失败样本，修正后重跑。交付原文差异、预览、测试证据及未通过项。不得把验算、局部预览或模拟结果称为生产验证。
