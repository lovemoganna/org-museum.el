# Org Museum 正文实验 V1

隔离原型。引擎基线 cd3914a，笔记基线 1e60d4a，笔记实验提交 1f9d9ed。两库均用本地分支 codex/interactive-v1。生产 Actions 仍锁定原引擎，不要推送本地分支触发发布。原型仅针对 SQL Chunk、局部本体索引和一篇无声明的对照笔记。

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

## 复现

在引擎根目录执行，假设同级 lab-notes 已检出实验提交且保留基线历史。使用 Python 3、Node 22.7+、Python duckdb、Git 和 Emacs。每次 build 使用新的输出目录。预览脚本在笔记库临时目录按原相对路径复制三个文件，沿用所在仓库 HEAD。预览不会部署，未推送的本地提交没有远程 raw 源文件。

```powershell
python tools/museum_pipeline.py validate --root ../lab-notes
python test/labs_verify.py ../lab-notes
node test/labs_worker.cjs
python tools/labs_preview.py ../lab-notes ../base-review --baseline --emacs C:/v/Emacs/bin/emacs-31.1.exe
python tools/labs_preview.py ../lab-notes ../site-review --emacs C:/v/Emacs/bin/emacs-31.1.exe
python test/labs_pages.py ../base-review ../site-review
python -m http.server 19831 --bind 127.0.0.1 --directory ../site-review
```

已有预览目录是 ../lab-preview。若本地服务仍在运行可直接访问。禁止把带旧站快照的三篇预览当成完整网站发布。无脚本验证可在浏览器禁用 JavaScript 后刷新。交付时本地服务也支持在 HTML 地址末尾、片段前加入 ?noscript 返回禁止脚本的 CSP，标准 http.server 不提供此选项。

运行既有测试时，旧站测试要求实际旧站检出目录。下例 Git 历史中的 38dc9a6 是加入 notes 前的快照。

```powershell
git clone --shared --no-checkout ../lab-notes ../legacy-review
git -C ../legacy-review checkout --detach 38dc9a6
$env:MUSEUM_TEST_LEGACY = (Resolve-Path ../legacy-review).Path
$env:MUSEUM_TEST_EMACS = 'C:/v/Emacs/bin/emacs-31.1.exe'
python -m unittest discover -s test -p 'test*.py'
```

## 实测记录与限制

- 134 份 Org 源通过 validate。Emacs 31.1 真实导出三篇和保留旧站页面。三篇原有 310 个标题锚点、476 个链接、1230 个 HTML ID、216 个源码块、标题、地址、WIKI ID 和 ingest ID 均保留。新增 3 个实验 ID，旧站 31 份 HTML 字节一致。普通页未引入实验资源，实际全局搜索 SQL 找到两篇。
- 50 项 unittest 在旧站快照上全部通过。另一次以当前笔记全集作为旧站测试输入并附加测试笔记，Emacs 超过 600 秒，未完成全量导出。两者覆盖范围不同。没有放宽超时，尚未定位耗时原因。
- 独立核验 265 组，包含声明 9、固定边界 16、随机 240，种子 20261225。排名 105、连接 105、均值 55。Node v24.7.0、DuckDB 1.4.0、系统 SQLite 3.45.3、随包 SQLite 3.54.1。Worker 有效 2 项、负例 9 项。独立复核发现 Infinity 与 NULL 混淆以及跨标题挂载，已分别改为有限数检查和逐格比较、限制属性抽屉并复测。
- 浏览器在真实导出页面逐项运行九个案例，全部显示核对通过。1280 视口正文实测 980，320 视口组件和实际结果容器宽度及滚动宽度都是 263。深浅主题、手改查询、错误反馈、窄屏字段展开、CSP 禁脚本静态正文已观察。未覆盖实体设备、所有浏览器、完整站点图谱和生产 Actions。未实现独立通用关系图、流程模拟和决策训练，V1 仅注册三种指定实验。作者技能是仓库内交付件，未全局安装。

## 回滚

原仓库主线、线上内容和 Actions 配置未改。停止本地预览即可退出。要重建原样可分别从引擎 cd3914a 和笔记 1e60d4a 建新工作树。若以后获准集成，先撤销两篇笔记的实验提交，再还原引擎锁定版本，按原 Actions 构建并核对线上 release 和锚点。不要覆写原工作目录或强推。
