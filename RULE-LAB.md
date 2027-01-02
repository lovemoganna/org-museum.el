# 受控规则实验 · 异常提币与局部本体模型

## 选题与验收

Org Notes 的 143 篇 Org 中，3 篇提到提币或新设备。选择 notes/knowledge/identity-fraud 下的 bc2f861e-13cf-4d93-b257-f70285a8b291.org，紧接“正常换机、本人资产迁移”反例。要验证的问题是旧 IP 能否命中、哪些证据缺失会改变判断。教学数据不代表 SentiLink 研究结论，也没有用于历史回测或生产处置。

| 能力 | 本轮开始时 | 依据与运行证据 |
|---|---|---|
| 特征与作用域 | 仅规范化 | Org-Skills de5056f 的 skills/ontology-constrained-analysis/references/ontology.md 要求保留未知。上述笔记列出调查线索，未登记四项教学原子。 |
| Lisp 与组合 | 仅规范化 | 同目录 lisp.md 与 skills/standards-engineering-loop/references/02-ontology-and-rules.md 第十三节给出模式。扫描该版本 skills 下 Python/JS 的 parse_lisp、parse_sexp、S-expression 等未发现可直接复用的执行器。 |
| AST 与校验 | 部分实现 | tools/museum_pipeline.py 的 metadata 和 inject_labs 已能处理受控实验。此前未识别本例的业务原子与三值语义。 |
| 静态图 | 部分实现 | skills/plantuml-diagram-engine/SKILL.md 指导选图。用本地 PlantUML 1.2025.2 渲染输出的六节点 WBS，未向第三方发送内容。 |
| 交互基础 | 已实现 | org-museum-interactive.el、resources/labs/window.js 等已有显式启用模式。此次仅复用发布入口、主题与正文布局。 |

## 作者操作

在加载本分支 org-museum-interactive.el 的 Emacs 中，在正文空行运行 M-x org-museum-rule，选择 withdrawal 或 m10。再次在引用行执行可校验注册表。删除这一行即可停用。全文校验与页面生成仍由 museum_pipeline.py 执行。每种规则在同一篇中限一次，可分别引用多种规则，前后留空行。

```org
#+MUSEUM_RULE: withdrawal
```

resources/labs/withdrawal.org 管理事实示例、受限规则与阈值。修改示例无须改规则。调整规则阈值只改 Lisp 中的一个整数。新原子、定义口径、主体范围变更需要审核 atoms.org 的范围与原子表，并核对受影响的教学反例。当前登记五个业务场景，不开放任意谓词。

布尔值或整数可为 unknown。金额范围为 0 至 50000 整数 USDT，阈值不可空。AND 遇假即假，OR 遇真即真，其余存在未知则未知。NOT 保留未知。未命中不代表安全。前端由 resources/labs/rule.js 本地计算，DuckDB 只用于独立测试。无脚本时保留嵌套静态树、Lisp 和 PlantUML 源码。正文既不执行 Lisp，也不执行 Babel。

## 第一条规则复核记录

- 用 python tools/museum_pipeline.py build --root ../museum-rule-notes --engine . --emacs C:/v/Emacs/bin/emacs.exe --output output/final 执行全站构建，输出目录每次须为新路径。143 条记录，10 个 legacy 条目。仅目标文章加载 rule.js 与 rule.css。与本地 V1.1 final 对比，已生成 collected 页面标题 ID 和文章链接序列未发现变化，目标页 10 个标题 ID、194 个链接。
- python -m unittest discover -s test -p "test_*.py" 共 130 项，128 通过，2 跳过。其中 Emacs 同步设置 MUSEUM_EMACS 后单独补跑通过。未运行需要 MUSEUM_TEST_LEGACY 的独立旧仓库夹具。Emacs interactive 与 SQL 两个 ERT 文件共 49 项通过。
- 在本地静态服务器运行 python test/rule_browser.py 文章URL。Chromium 修改真实控件，三个布尔原子各三态，金额取 19999、20000、20001 或空，共 108 组，六个节点逐一与独立 DuckDB SQL 核对。另测无效金额、同时空阈值、重置、滑块、展开、深浅主题、无脚本节点关系与两份源码一致性。Node 单测 NOT 的真、假、未知。
- 反例修复包括金额窗口定义漂移、IP 极性反转、根组合被替换、无效输入后切换其他控件，以及查看 Org 源码时出现导出占位符。
- 本机一次 Emacs 插入含 Python 校验约 0.77 秒。内存编译及渲染五批各 100 次，中位约 0.23 毫秒每条，不含全站导出。将 20000 改成 21000 一处，载荷、静态树、Lisp、PlantUML 同步更新。单独维护静态图只需更新一处，若另存 Lisp 则至少再改一处。只需静态展示时继续直接用 PlantUML。未计时真人制图，也没有证据推断学习效率或人工节省比例。

回滚先移除文章引用并重建，再撤回引擎改动。本地原型未修改线上引擎锁定版本。正式发布需另行批准并同步锁定版本。

## 复用验证 · M10

来源为 notes/knowledge/local-ontology-model-index 中的 M10。文章增加一行 #+MUSEUM_RULE: m10。resources/labs/m10.org 登记事件和规则版本的关系。币种一致为是时才比较金额，不一致时未命中，币种缺失时未知。样本取原文 E1、E2、E3，金额与阈值输入范围为 0 到 500 整数 USDT。此范围服务于阈值附近的教学操作。

复用同一解析器、求值器、页面模板与图形生成器。新增的依赖条件 requires 仅在发布器内绑定，M10 的金额比较依赖币种相同。本例有序求值，注册表校验确保币种节点在前。当前只验证一个数额、一个可调阈值及布尔条件。新业务关系和教学反例仍须人工审核。

### 图形与代码

两篇文章的代码使用 Markdown 围栏代码块对应的 pre/code.language-* 结构。离线高亮仅覆盖生成器使用的词法子集。复制 PlantUML 后单独渲染时，将同目录的 style-ink-and-signal.puml 一并放在源码旁。网页已自动应用，不需要读者安装 Java。

样式取自 Org-Skills de5056f34702869f99e28d5ddb0a0db4e35a97c8 的 skills/plantuml-diagram-engine/styles/style-ink-and-signal.puml。保留本地快照，不在访问文章时下载远程代码。用 PlantUML 1.2025.2 生成浅色及深色 WBS。仅保留矩形、直线和文本属性，丢弃原样式 svginteractive 引入的脚本。图的布局缓存使用五位数预留宽度。改阈值不用重画，改样式或结构后在引擎根执行：

```sh
python tools/render_rule_diagrams.py ../.utils/plantuml/plantuml.jar
```

提交生成的 resources/labs/*.wbs.json。构建时核对样式与结构摘要，禁止使用过期布局。普通构建无需 Java。先用本地服务器托管构建目录，再分别运行 test/m10_browser.py 和 test/rule_browser.py，参数为对应的文章 URL。

## 原子注册表与维护边界

运行 M-x org-museum-rule-atoms 打开 resources/labs/atoms.org。注册表是引擎内受信的 Org 文件，网站文章只有规则引用权。范围表定义主体、粒度、时间与组合依据。原子表用范围和 ID 联合定位，账户的 amount 与事件的 amount 不能混用。规则表决定可选的文件名、范围、标题与上限。M-x org-museum-rule 直接从规则表读出选项和中文标题。

- 日常写文章只插入一行引用。开发分支的文件需要在本分支引擎中加载。
- 同范围新变体只需在 rules 表加一行，并在同目录创建同名 .org 文件。参考 m10.org。samples 写一行起始输入，checks 沿用同样的列顺序，最后一列写预期。T-1、T、T+1 代表围绕规则阈值的相对测试值。checks 须覆盖 true、false、unknown 和 T、T-1。阈值为零时改测 T、T+1。每项金额都须落在教学范围内。每个逻辑叶子只能引用一次。表达式由受限解析器读取，不运行 Lisp。
- 同结构仅改变阈值时会自动复用已有布局。结构不同需重新生成图形。金额模型支持布尔条件、一个 USDT 整数阈值及可选的同币种前置条件。案件模型另见下文。其他单位、任意关联、复杂依赖链均不在范围内。
- 改动原子或范围后，校验会报告新摘要并暂停使用。请先核对来源、单位、时间口径与组合依据，再将已审核的摘要更新到 resources/labs/atoms.sha256 并复跑测试。摘要仅用来提示定义发生变化，不能替代人工审核。普通 Org 表格对齐、增加规则、修改示例与阈值均无需更新摘要。
- python tools/rule_lab.py --list 检查登记表，python tools/rule_lab.py m10 预检具体规则。设置 MUSEUM_EMACS 后运行 python test/registry_reuse.py。在临时目录添加阈值 200 的练习，用 Emacs 自动选择、发布器装配和 Chromium 交互验证 199、200 和空值。该练习不会写入真实知识库。

## M11 案件生命周期

在 M11 正文空行用 M-x org-museum-rule 选择 m11，生成 #+MUSEUM_RULE: m11。它与 M10 在同一篇中，分别绑定自己的参数和重置操作。共用一份运行时、规则树、Lisp、PlantUML 和复制控件。

来源为局部本体模型库 M11。A、B 同于 12 月 1 日开启，B 于 2 日结案。9 日假设重开为额外教学反例，默认原始记录排除它。观察日取当天结束，天数为自然日差，严格大于阈值才超时。这些是教学约定，未连接业务系统或历史工单。观察日 8 日 A 已过 7 天，9 日才超过 7 天。观察日 10 日，B 在原始记录中排除，若模拟重开，起点未定则未知，从 9 日算为 1 天，从首次开启算为 9 天。

resources/labs/m11.org 的 events 表为状态来源。只支持 12 月、1 至 6 案、同月首日开启，每案日期严格递增，最多一次结案和一次可选重开。同日冲突、未来日期越界和非法状态顺序均拒绝。观察日后的事件不参与求值。按日计时的 checks 表使用 T 和 T+1，阈值为 30 时使用 T 和 T-1。阈值输入为 0–30 天。无脚本时保留事件清单、判断条件及静态图。

在独立目录中用 python test/m11_browser.py 加文章 URL 检查导出结果。测试用 DuckDB 取观察日内末条记录，再按计时方式计算天数，比较两个案件在 31 个日期、4 个情境、3 个阈值下的结果。并验证无效输入、同页重置隔离、无脚本阅读和主题切换。

## M07 时间窗口、累计流入和频次

来源为《局部本体模型库》M07。原文中的四笔交易、起止时刻、预期合计全部从同一标题下的两行样本读取。只需在其后独立一段写 #+MUSEUM_RULE: m07，也可在空行用 M-x org-museum-rule 选择 m07。Emacs 在插入前用发布器核对样本，若金额改动，预期也要按原文口径重新核对。

支持的文字格式沿用现有文章。时刻为同日 HH:MM，金额为带正负号的整数，交易间以半角分号分隔，起止为整点。最多 16 笔，每笔绝对值不超过 50000。精确的原始例子见笔记 M07，代码块示例不参与提取。前后时刻统一按 UTC 演示。该版本限单账户单币种，不含换汇或跨日。

原文给出 10 点至 11 点的流入为 50。实验教学设定为 USDT、累计流入至少 50 且至少 2 笔，两个门槛均可调节。这些不是原文的生产策略。向后平移一分钟后，10 点的 20 移出，11 点的 40 移入，合计增至 70，仍为 2 笔。只统计起点及之后、终点之前的正数，每行是一笔，同分钟不去重。窗口外空值不影响判断；窗口内金额缺失时，完整合计与笔数均标未知。可输入负数或零构造反例。

规则文件 resources/labs/m07.org 用 T 表示金额门槛、N 表示笔数门槛。规则树、Lisp 与 PlantUML 从同一 AST 生成。改变参数不重画布局，分别替换两个标签。原文未使用自动执行代码。测试入口 test/test_m07.py 和 test/m07_browser.py。

## M08 充值后快速提现

在《局部本体模型库》M08 的规则、样本和预期三项之后另起一段，使用 `M-x org-museum-rule` 选择 `m08`。撤回时删除该段的 `#+MUSEUM_RULE: m08` 即可。发布器读取同一标题内的原文，核对“每笔提现匹配最近严格更早同账户同币种充值”、分钟阈值及两笔预期。改写匹配口径需要同步审查解析和计算逻辑。

原文限同日 UTC、分钟精度、一个账户和一种币种。D1 为 10:00，W1 为 10:30，W2 为 10:31。默认阈值含第 30 分钟。每笔提现独立判断，充值可重复匹配。可选的 D2 仅用于构造反例，默认不追加。试将其设为同账户同币种的 10:30，W1 排除同刻的 D2，W2 则改为匹配 D2。最近时刻并列时保留全部候选。若已确认 D1 在前而 D2 时间缺失，前序存在为真，最近间隔未知。其他账户或币种的缺失时刻不影响结论。时序关系不证明资金来源。

用 `python test/m08_browser.py <模型库页面URL>` 核对页面。独立 DuckDB 查询按严格先后过滤并以 DENSE_RANK 保留并列值，覆盖 1176 组输入。另测未知、越界、重置、深浅主题和关闭 JavaScript 后的正文。

## 模型库的复核流程

仅对局部本体模型库 M01 至 M14 生效。日常编辑仍然只改 Org 正文、样本、预期与实验。属性抽屉里的 `:MUSEUM_REVIEW:` 由工具维护，无须手填。

1. 保存时，Emacs 异步比较每个模型的正文、实验声明和已解析规则。发生变化的状态行显示“待复核”。提示只在缓冲区中显示，保存不会重写原文。用 `C-u M-x org-museum-interactive` 可定位第一处问题。
2. 作者先核对业务口径、预期答案和反例。运行 `M-x org-museum-model-review`，或在空行打开 `M-x org-museum-interactive` 选择“复核模型库”。本地需要 Git、Emacs、Python、DuckDB、Playwright 和 Chromium。
3. 确认后，系统用当前缓冲区和其他笔记的已提交版本在临时目录构建，运行 DuckDB 和浏览器回归。进度与失败详情可在 `*Museum 模型复核*` 查看。通过后仅更新当前缓冲区内受影响的记录，由作者保存。失败、取消确认或核验期间再次编辑均不会写入旧结果。
4. 发布器阻止过期记录通过。发布作业还会独立执行 `test/ontology_audit.py`，不会把记录本身当成通过测试的证明。

核验以现有平铺模型结构为限。模型内新增子标题、改变字段语法或改写固定测试场景时，先复核相应的测试。业务口径由人判断，系统不会把计算值自动写成预期答案。章节外的普通说明与空行不触发重验。修改共享规则后，重新打开模型库、保存或检查整篇即可看到受影响的章节。

## 用 DuckDB 核对规则

文章继续只写一行 `#+MUSEUM_RULE: m07`。异常提币、窗口流入、充值后快速提现、事件金额和案件超时共用同一套转换。原子、类型和前置条件取自 `resources/labs/atoms.org`，阈值和教学反例取自相应规则的 Org 文件。

- 在声明行运行 `M-x org-museum-rule-check` 核对当前规则。用 `C-u M-x org-museum-rule-check` 核对全部已保存的注册规则。需要 Node 和 Python DuckDB。核验不会保存、发布或修改模型的复核记录。
- 网页先显示规则树计算。展开“用 DuckDB 验证判断与反例”后可以查看本次输入、阈值附近的对照与缺失值。点击“运行核验”才创建隔离的 DuckDB-Wasm 实例。展开行可逐节点对照真、假和未知。修改输入会清除旧结果并停止未完成的查询。
- SQL 直接从已校验的树生成。特征列使用固定别名，取值仅允许布尔、整数和 NULL。SQL 与规则树分别计算，比较包括前置条件和每个中间节点。SQL 折叠区可以查看与复制实际执行的查询。
- M07、M08、M11 先由 DuckDB 从当前原始记录重算全部窗口、提币匹配或案件状态。逐项对照页面特征，并检查选中记录与规则输入一致。不同则停止。后续边界反例单独扰动特征，不保证每个反例都能从当前原始记录产生。
- M07 可改交易时间、金额、起点和宽度，播放时每秒推进一分钟。M08 可改事件时间和匹配条件。M11 可改结案和重开日期，逆序会暂停判断。重置恢复 Org 样本。
- M07 的可选 Org 命名表 `outcomes` 给出 2–16 个不同 UTC 时刻和独立布尔标签。沿用文章的规则引用即可，无需手写脚本。展开模拟回测，按每个时刻之前的左闭右开窗口比较金额 A 和笔数 B 的三种组合。调整起点只影响当前窗口，调整宽度影响全部观察点。
- 标签是教学假设。重叠窗口分别计次，未知排除在比率和工时之外。工时为命中次数乘单次调查分钟数。模拟使用浏览器规则树，独立 DuckDB 对照在测试中执行。没有历史业务数据，不能据此认定生产策略表现。

本地回归可执行 `python test/rule_sql_oracle.py`、`python test/rule_sql_browser.py SITE` 和 `python test/sql_startup.py SITE`，其中 SITE 为全站构建目录。


## 在文章中调整教学阈值

沿用登记值时，继续用 `M-x org-museum-rule` 插入单行引用。需要在文章中保留不同阈值时，使用以下流程。

1. 在 Org 正文空行运行 `M-x org-museum-rule-inline`，选择已有规则。若使用独立检出，先将引擎目录加入 load-path 并加载 org-museum-interactive.el。
2. 修改数字。在块内再次运行同一命令。只读预览会显示中文命中条件、规则树与 DuckDB 的逐节点核验统计、反例、Lisp、PlantUML 和 SQL。需要 Python、duckdb 和支持 ES 模块的 Node。命令读取当前缓冲区，校验失败时关闭过期预览。
3. 按原流程发布。文章中的源块仅作数据读取，导出副本用实验占位符替换整个块，源码视图保留输入。普通代码块不启用实验。

例如，下面的模板把事件门槛调整为 120 USDT。

```org
#+begin_src lisp :museum interactive :eval never
(事件金额阈值
  (AND
    (= 币种一致 true)
    (>= 事件金额 120)))
#+end_src
```

同一规则每篇文章只出现一次。标题、原子、组合和图形必须与登记的业务语义一致，数字仍需通过教学边界与反例校验。M07 和 M08 要求同一标题下已有相符的原始样本与预期。已审核的局部本体模型索引保留单行引用和原有复核流程。新原子和新作用域先登记和审核。已有作用域内的独立组合使用下方流程。

### 本地复验

- 运行 `python -m unittest discover -s test -p "test_*rule*.py"`。
- 运行 `emacs -Q --batch -L . -l test/org-museum-interactive-test.el -f ert-run-tests-batch-and-exit`。
- 在隔离笔记副本中将 identity-fraud 的 withdrawal 引用换成生成的模板，将阈值设为 21000。对该副本执行完整构建后，运行 `python test/inline_browser.py <构建目录>`。该用例使用特定阈值，不能直接对默认文章执行。

## 从已登记原子自由组合

在正文空行按 `C-u M-x org-museum-rule-inline`，选择同一业务范围的模板。系统为标题加上“自拟”，避免修改已审核规则。修改名称和条件后，在块内运行 `M-x org-museum-rule-inline` 即可预览。原子定义可通过 `M-x org-museum-rule-atoms` 查阅。

以局部本体模型 M11 为例，以下派生问题可核对第 7 天和第 8 天的差异。

```org
#+begin_src lisp :museum interactive :eval never
(七日内仍未结
  (AND
    (= 案件未结 true)
    (NOT (> 已过天数 7))))
#+end_src
```

- 保留登记标题时沿用原有审核、样本和反例。使用新标题时只验证特征层，输入初值取比较常量。不会继承原始记录、时间线和回测标签。标题在同一篇文章中须唯一。
- 同一范围内可组合 AND、OR、NOT，最多 6 层、4 个不同原子，每个原子只出现一次。布尔条件用 =，数值沿用登记比较符和单位。需要前置条件时，最外层 AND 的第一项须确认该前提为真。不能从自由文本判断业务意图是否合理，仍需作者审阅。
- 新图在 Emacs 预览和发布时用 Java 与 PlantUML 1.2025.2 本地生成。可用 MUSEUM_PLANTUML_JAR 指向受信版本，默认读取引擎上级的 .utils/plantuml/plantuml.jar。渲染器只接收程序生成的 WBS 并嵌入本地 Ink and Signal 样式。旧图不需要 Java。
- 复验用例见 test/test_composed_rule.py。M08 对照同账户同币种前序充值与 30 分钟边界，M10 对照币种、99、100 与空值，M11 对照未结、7、8、9 天。另有 M11 取反、提币上下文中的登录组合和窗口双阈值派生例。可在隔离副本的 identity-fraud 文中追加六个测试块，完整导出后运行 python test/composition_browser.py 构建目录。
