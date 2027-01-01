# Org Museum 正文阅读与实验 V2

站点默认阅读栏宽为 980 CSS 像素。已有手动偏好继续生效，窄屏按可用宽度重排。旧文章只迁移阅读设置、样式版本和侧栏中的隐私占位链接。原始正文保持不变。

## 实验协议

V1 继续支持三个 SQL 单元。打开 SQL 后选择「比较两种写法」，左侧 A 可保留自定义查询，右侧 B 初始载入当前规则。两条查询使用同一批虚构数据，在独立 DuckDB-Wasm Worker 中执行。对比列名、行顺序与值，结果只代表当前样本。

V2 在原有叶子章节下声明 variable、relation、process 或 decision。每个实验使用本节 CUSTOM_ID。标题属性抽屉紧跟标题，声明后以独立静态段落结束本节。决策题避免提前给出结论，禁用脚本时可展开参考判断。发布器重新验算可计算结果，决策参考答案的业务依据仍需作者审核。详见 [技能及字段](skills/interactive-knowledge-engineering/SKILL.md)。

SQL 编辑器保留原生选区和撤销。行号按换行符计数，软换行不增加行号。按 Ctrl+Enter 或 ⌘+Enter 执行当前实验。词表校验能定位时显示查询侧和错误行。单栏对照预期，双栏按位置比较 A 与 B，差异数包括列名和缺失单元格。引擎每次初始化最多 60 秒，失败重试一次，收到就绪消息后才开始 5 秒查询计时。

V2 decision 可选顶层 counter，字段限定为 facts、answer、evidence、condition 和 expected。与原题共用问题和选项。两组事实按集合比较，答案和依据也必须改变。作者命令 `draft decision.json --paired` 可生成一条可切换情境的声明。未作答前不可见另一情境的解释。两种情境都保留无脚本折叠答案。

## 复验

从引擎根目录运行。笔记目录按实际位置调整。预览输出应使用新目录。浏览器测试依赖 Python Playwright 和 Chromium，持续集成使用运行器自带的 Chrome。

```powershell
python tools/museum_pipeline.py validate --root ../org-notes
python -m unittest discover -s test -p "test*labs.py"
node test/labs_worker.cjs
python test/labs_verify.py ../org-notes
python skills/interactive-knowledge-engineering/lessons.py scan ../org-notes
python tools/labs_preview.py ../org-notes ../lab-preview-v2 --emacs C:/v/Emacs/bin/emacs-31.1.exe
python tools/verify_labs.py ../org-notes --site ../lab-preview-v2
python -m http.server 19835 --bind 127.0.0.1 --directory ../lab-preview-v2
```

另一个终端执行 `python test/lesson_browser.py http://127.0.0.1:19835/`。线上发布前后按 Org 核验七类声明和九个运行资源。发布源只认 museum.json 和工作流中锁定的同一引擎提交。回滚时在笔记库以单个提交撤销本轮工作流、版本锁定和新增声明，再运行原有发布核验。不重写任何仓库历史。

## V1 历史设计与验证记录

下文仅记录初版设计与原型阶段命令。初版超时已在 158320b 解决，135 篇测试通过，V1 已发布。现在请使用上方 V2 命令。

## 教学设计

[Cuvii 的《字体排版》](https://cuvii.dev/notes/zh/typography/)把同一行高比例应用到标签、标题和正文。读者能在保持文本不变时判断字号改变造成的差别。字距实验又把整段字距和局部字偶距拆开。这里沿用控制变量、并排观察和主动找反例的顺序。正文先写问题和静态推演，实验紧跟对应知识单元，查询默认折叠。读者可先观察数据与结论，随后独立执行 SQL。正文默认 980 CSS 像素，保留手动偏好。窄屏把输入和结论改为上下排列，实际 SQL 值逐字段列出，按 [W3C 重排指南](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)检查 320 CSS 像素。未做完整 WCAG 审计。

|入口|建议动手操作|检验理解|
|---|---|---|
|SQL-WIN-009|两组并列再改升序，比较三列|第一名 E，C 和 D 同为第二，A 和 B 的 RANK 为 4、DENSE_RANK 为 3。只有 ROW_NUMBER 在窗口内按 ID 打破并列。|
|SQL-JOIN-002|保留两条相同标签键，从 LEFT 切为 INNER|左表 200 变 300，再变回 200。A 仍被算了两遍，B 和 C 已丢失。相等的总额掩盖了错误。|
|M03|把 C 的余额改为 900，再把币种改为 USDT|第一步只有 B 超均值，第二步均值升至 400，只有 C 入选。原文的模型状态保留，实验仅对虚构样本验算。|

## 实现和信任边界

- 每个叶子标题一条单行 MUSEUM_LAB JSON 声明。详见 [作者技能与协议](skills/interactive-knowledge-engineering/SKILL.md)。Python 发布器校验白名单、属性抽屉、类型、规模、预期行值和声明位置。保留原始隐私、链接、无 Babel 和产物校验。仅在指定标题的静态推演后插入转义数据及固定资源路径。普通页面不引用实验模块。不要手改生成 HTML。
- resources/labs/runtime.js 纯计算并生成受信查询。ui.js 只创建 DOM、处理输入和反馈。按当前规则对比列名、行序和单元格。读者手改 SQL 后保留查询，可载入当前规则或重置。JS 失效时仍显示原文、静态推演和提示。
- Org 的 SQL 和 DuckDB 源码块在「复制」右侧提供「运行」。点击后在代码下方显示结果，可停止或关闭。不会自动执行，不会写回源文件，也不连接 DuckDB Editor Pro 的工作区。每次运行只保留当前查询的临时数据，不能引用前一块创建的表。
- 在同一代码块中定义和调用宏、序列与预编译查询。练习可用 `CREATE MACRO demo_tax(x) AS x * 1.1` 或 `CREATE SEQUENCE demo_seq START 1` 配合 `nextval('demo_seq')`。标量宏仅接受单参数和一个数字的四则运算，表宏限单参数筛选 VALUES 样例。预编译名限 q 或 stmt，SELECT 末尾按 id 或 salary 比较一个 $1 参数，使用 `EXECUTE q(2)` 传整数，可用 `DEALLOCATE q` 释放。
- 主键冲突教学块可声明 `:expect-error duplicate-key`（见 README）。只匹配最后一条 INSERT 的主键重复错误，其他错误仍报告失败。优先遵守 `:run no`。
- 不依赖扩展的宏和主键练习按需加载同版本的 duckdb-eh.wasm，需要浏览器支持 WebAssembly 异常处理。普通查询和签名扩展沿用 duckdb-mvp.wasm。每次运行只下载或复用一种模块。
- 递归练习限 `WITH RECURSIVE t(n)`，起点用 SELECT 或 VALUES 给出非负整数，每轮加 1，以 `n < 整数` 终止，最多 150 行。动态 PIVOT 仅接受 `s(item,q,amt)` 的短字面量样例，最多 15 条输入，按 item 分组，对 q 转列并汇总 amt。其他 PIVOT 仍需显式 IN 列表。
- 账户、交易和员工练习的指定临时表或视图在创建后直接预览。可用 DESCRIBE SELECT 检查列类型，用 EXPLAIN SELECT 查看执行计划。索引与注释练习只能操作本段创建的表，目录查询仅展示临时库匹配项。使用 isinf、isnan 或 isfinite 的示例可显示 Infinity 和 NaN。
- 先用 COPY 创建指定内存 CSV，再运行 `SELECT * FROM glob('chunk_*.csv')`。模式区分大小写，只返回本段生成的匹配文件，不能浏览本机目录。
- 依赖本地挂载、安装或线程设置的 Org 示例可用 `:run no` 保留复制、收起和运行条件说明。旧版 pages/sql 归档在发布时识别已知语法片段、外部连接、模板和跨块操作，不改写原始归档。仅展示的块不进入可运行目录。
- 数据库目录课的 analytics 建表和 mood 枚举示例在一次性内存库执行并预览结构。四表校验和 UID 类型检查使用 `:dataset fiat` 对应的虚构数据，不解析或访问工作簿。仅开放示例中的两种受限目录查询。
- 正文代码块支持最多 12 条受限语句，可在一次运行中查询和修改本段创建的临时表。实验编辑器接受单条 SELECT 和绑定的虚构表。禁用外部访问、扩展自动加载和安装，锁定配置。整段最多 12000 字符，每条最多 3000 字符，每个查询结果限 16 列、150 行。正文模块首次加载限时 12 秒，失败后换地址重试一次，限时 30 秒。引擎每次初始化限时 60 秒，失败重试一次。用户取消或 SQL 已发出时不重试，执行限时 5 秒。内存限制 96 MB 仅针对 DuckDB 管理的缓冲区。未做通用恶意 SQL 或浏览器漏洞审计。
- 使用同源、按点击加载的 DuckDB-Wasm 1.32.0，首次获取 MVP 模块约 39.4 MB（未压缩）。依赖许可见 resources/labs/duckdb.LICENSE。SQLite 仅用于 Python 离线对照测试。运行 node test/labs_worker.cjs 测试随站发布的 WebAssembly。

### 更新浏览器 SQL 引擎

在 tools/duck-ui 下运行 `npm ci --ignore-scripts` 和 `npm run build`。更新依赖时同时核对 DuckDB、Apache Arrow 的许可证与 NOTICE。日常发布直接使用仓库中的 JS 和 Wasm，读者不需要安装 npm 或连接第三方 CDN。

### SQL 代码块草稿

「编辑」开启当前块的临时草稿。「格式化」按 DuckDB 方言排版，也可直接从原文进入草稿。复制和运行使用当前内容，Ctrl+Enter 或 ⌘+Enter 可运行。再修改时清除旧结果。重置恢复原文，刷新会丢弃草稿，不写入 Org。格式化不执行 SQL，也不会提前加载 Wasm。执行仍受原有只读词表及资源限制。
在 tools/duck-ui 执行 `npm ci --ignore-scripts` 后，`npm run formatter` 可从锁定的依赖重建 resources/labs/formatter.js。

### SQL 代码块兼容性审查

在发布器目录运行 `python tools/audit_sql.py SITE OUTPUT.json`。SITE 是已构建站点，输出会包含 SQL 原文，请放在站点之外。需要 Python Playwright 和 Chromium，可用 MUSEUM_TEST_CHROMIUM 指定浏览器。默认使用当前发布器的 resources/labs，使用 `--assets SITE/resources/labs` 可测试对应产物。

工具仅在本地手动运行，浏览器拦截请求并只提供可信的 Worker、样例数据及同源计算依赖。每块 SQL 经过与页面一致的校验，每块执行限时五秒。批量测量按发布页标记绑定样例，分组复用只读连接，执行文件和多语句案例后重建连接，不记录返回的单元格。成功仅说明可以返回结果，需另行验证预期值。网页仍为每次点击创建独立 Worker。

正文允许 SQL 字符串外的行注释和有限的 DuckDB 函数，限制序列参数、填充长度及格式字符串。原有实验编辑器保留独立的受限词表。禁止递归、外部文件和第三方扩展。仅登记的 JSON、CSV、Parquet 和 Excel 样例可在内存中读写。站点在锁定配置前按需加载JSON、ICU、Parquet 和 Excel 官方签名扩展，正文不能自行指定扩展来源，详见 [控制与示例](README.md)。

## SQL 复核与网页参数

在 Org 源块中运行 `M-x org-museum-sql-review`。本地需要 Emacs、Python、Playwright、Chromium、Node 和仓库中的 DuckDB-Wasm 资源。只有显式复核才会执行 SQL，保存只做静态检查。每个块使用新的浏览器工作线程，不能依赖上一个块执行的结果。

- `M-x org-museum-sql-review-changes` 只复核当前文章未确认或有变化的块。加前缀 `C-u` 可全篇重跑。首次复核长文可能需要数分钟。
- 结果按差异或错误、人工核对、声明值一致、未执行分组。批量 `C-c C-c` 只记录声明值一致的块。人工项在单块复核窗口核对后单独确认。不会自动保存笔记或发布。
- 确定的数字差异会给出行、列和前后值。对于单个数值和 C01 的加薪说明，只有替换后重新比对能通过，才提供 `C-c C-u` 采用建议。请先确认 SQL 语义正确。写回预期后仍需重新复核，`q` 可放弃。
- `M-x org-museum-sql-impact` 从保存的笔记中列出共享样例组的引用，按回车跳转。组内任意表变化会保守地使同组记录失效，包括内存文件夹具。清单按当前 SQL 推断，无法追踪外部文件变化、任意动态表名或运行时版本。
- 九篇实战专题 A01–I10 继续沿用标题下的 Org 复核注释，发布检查会拦截缺号、重复、过期及结构错误。其他 SQL 块确认后只将摘要写入本机 Emacs 目录下的 museum-sql，不新增正文元数据或发布门槛。清除本机记录会触发重新复核。不要把摘要视为业务验证或防篡改保证。

复用原文中的“应得到”、预期说明和表格。仅逐项对照明确列出的值，未列出的列不参与判断。多步骤、随机值、近似统计、截断、缺少预期、歧义说明等交给人工判断。报告每个结果最多显示 50 行。关闭运行的块不执行。

### 用 Org Babel 数值变量控制网页 SQL

```org
#+begin_src sql :exports code :var low=5000 :var high=6000
SELECT name, salary FROM demo_employees
WHERE salary BETWEEN $low AND $high ORDER BY id;
#+end_src
```

网页初始使用默认值。修改数值后按回车或运行，重置恢复原值。临时参数不会修改笔记。每块最多 8 个变量，变量名限 ASCII 字母、数字与下划线且不能以数字开头。支持正负定点数，整数最多 9 位，小数最多 6 位。变量必须在 SQL 代码中独立引用，字符串、注释和窗口对照不支持插值。不会调用 Babel 求值、执行 Lisp 或解析变量中的任意表达式。
