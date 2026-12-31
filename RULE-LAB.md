# 受控规则实验 · 异常提币与 M10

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

在加载本分支 org-museum-interactive.el 的 Emacs 中，在正文空行运行 M-x org-museum-rule，选择 withdrawal 或 m10。再次在引用行执行可校验注册表。删除这一行即可停用。全文校验与页面生成仍由 museum_pipeline.py 执行。每篇限一条，前后留空行。

```org
#+MUSEUM_RULE: withdrawal
```

resources/labs/withdrawal.org 管理事实示例、受限规则与阈值。修改示例无须改规则。调整规则阈值只改 Lisp 中的一个整数。新原子、定义口径、主体范围变更需要同步审核 tools/rule_lab.py 的受信白名单和教学反例。当前登记两个业务场景，不开放任意谓词。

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
