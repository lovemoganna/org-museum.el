# Org Museum 正文阅读与实验 V2

站点默认阅读栏宽为 980 CSS 像素。已有手动偏好继续生效，窄屏按可用宽度重排。旧文章只迁移阅读设置、样式版本和侧栏中的隐私占位链接。原始正文保持不变。

## 实验协议

V1 继续支持三个 SQL 单元。打开 SQL 后选择「比较两种写法」，左侧 A 可保留自定义查询，右侧 B 初始载入当前规则。两条查询使用同一批虚构数据，在独立 SQLite Worker 中执行。对比列名、行顺序与值，结果只代表当前样本。

V2 在原有叶子章节下声明 variable、relation、process 或 decision。每个实验使用本节 CUSTOM_ID。标题属性抽屉紧跟标题，声明后以独立静态段落结束本节。决策题避免提前给出结论，禁用脚本时可展开参考判断。发布器重新验算可计算结果，决策参考答案的业务依据仍需作者审核。详见 [技能及字段](skills/interactive-knowledge-engineering/SKILL.md)。

SQL 编辑器保留原生选区和撤销。行号按换行符计数，软换行不增加行号。按 Ctrl+Enter 或 ⌘+Enter 执行当前实验。词表校验能定位时显示查询侧和错误行。单栏对照预期，双栏按位置比较 A 与 B，差异数包括列名和缺失单元格。加载和初始化最多 60 秒，收到就绪消息后才开始 5 秒查询计时。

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
- 审查 DuckDB Editor Pro 的 [服务实现](https://github.com/lovemoganna/DuckDB_Editor_Pro/blob/HEAD/services/duckdbService.ts) 后保留原站编辑器入口。该服务依赖工作区、文件导入和 DuckDB 内核。正文只需内存表，选用 [sql.js](https://sql.js.org/) 1.17.0 内嵌 WebAssembly。浏览器执行 SQLite，DuckDB 只参与离线验算。不可把 SQLite 结果当作 DuckDB 方言兼容证明。
- 每次运行临时创建 Worker，在本地加载 sql-wasm-inline.js，绑定虚构行，开启 query_only，只接受受限词表内一条 SELECT，最多 3000 字符、16 列、150 行、5 秒。无远程表、文件、扩展或凭据接口。非有限数报错。运行时要求现代浏览器、Worker 和 WebAssembly。限制不等于通用不可信 SQL 沙箱，未做内存耗尽或浏览器漏洞审计。仅限本实验使用。
- 第三方资源来自 npm 包 sql.js@1.17.0 的 dist/sql-wasm-inline.js 和 LICENSE，保留为 sql.js.LICENSE。JS 的 SHA256 为 b2e4d04078fbf750e1d8d4b5b1a6e8e704aa770b88ff2a9a424838ba4ae95259。主线程不预载数据库。
