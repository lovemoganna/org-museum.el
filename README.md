# org-museum.el

## 交互组件 V1.0 · 日常使用

交互组件的功能范围已冻结，基线标签为 [interactive-v1.0.0](https://github.com/lovemoganna/org-museum.el/tree/interactive-v1.0.0)。标签单独标记交互组件，不改变发布器版本或现有 Org 声明格式。

本版保留 10 种表单实验、6 种表格操作和 DuckDB-Wasm 代码块。日常写作优先复用已有组件，只有读者能通过改变输入验证结论时才插入实验。已有笔记无需迁移。

在实际使用中遇到问题，记录出错的命令、最小输入、预期和实际结果即可。优先修复影响正文、计算正确性或保存的缺陷。新增组件留到有可复现的教学需求时再评估。

## 在 Emacs 中创建和编辑实验

在标题下的普通空行运行 `M-x org-museum-interactive`，选择一个实验。带「表格」前缀的选项直接插入 Org 例表，其余选项打开中文表单。已有实验在 `#+MUSEUM_LAB:` 行运行同一命令，回车默认预览，也可选择编辑、移除或检查整篇。移除需确认，标题和 ID 保留。

例如选择「加权均值与阈值」，把第一行样本的 10 改为 7。

```text
问题：加权均值达到阈值了吗？
样本|数值|权重：甲|7|1
样本|数值|权重：乙|20|3
阈值：17
```

按 `C-c C-p` 用当前表单预览，示例将显示 16.75，低于阈值 17。继续改动后再次按键即可刷新预览。预览不会创建 ID 或改动原笔记，也不会把浏览器里的修改写回表单。按 `C-c C-c` 校验并写回，按 `C-c C-k` 放弃。写回只修改原缓冲区，不自动保存或发布。编辑期间原笔记发生变化时会停止写回并保留表单。

本地 Org 文件中的已知实验声明默认显示为一行摘要，例如 `▶ 加权均值与阈值 · 2 个样本`。在该行按 `TAB` 切换摘要和原始声明，折叠不改变文件内容。要改数据，建议直接在摘要行用 `M-x org-museum-interactive` 选择「编辑实验」。

- 修改中文冒号后的值。复制整行可增加样本，字段用半角竖线分隔。含竖线的文本用英文双引号括起。布尔值用「是」或「否」，空值用 `NULL`。
- 决策答案序号从 1 开始，参考答案由作者选择。可在末尾增加「反例事实」「反例答案序号」「反例证据缺口」三行，按需加「反例适用条件」。反例要改变事实、答案和证据。预期结果自动计算。
- 普通实验包括加权均值、共享设备、余额、关系、过程、决策和均值与空值。自动复用合法的 CUSTOM_ID，缺失时才生成。每节限一个声明。属性抽屉必须紧跟标题。
- 发布器为窗口排名、连接对比、同币种均值保留固定 ID，分别为 `sql-win-009`、`sql-join-002`、`m03`。已有 ID 不会被覆盖。复制完整场景可添加对照组，场景名不能重复。普通章节也可以直接选表格的排名或关联功能。

保存本地 Org 文件后，Emacs 在后台把新增或变动的实验声明、所属标题 ID 和关联表格交给本机 Python 检查。只改正文不会触发这项增量校验。错误显示在声明行末尾，修正后再次保存即可清除。受管笔记仍保留原有的后台文件检查。增量校验不阻止保存，也不代替发布校验。

在笔记任意位置用 `C-u M-x org-museum-interactive` 检查整篇实验、表格和 SQL 头参数。带行号的问题会定位到第一处，修正后重新检查。写回与检查通过标准输入把未保存的整篇笔记交给本机 Python 校验，不运行 SQL、Babel 或发布流程。

## 在 Emacs 中预览当前实验

统一入口为 `M-x org-museum-interactive-preview`。直接读取未保存的修改，不写回笔记。

| 光标位置 | 预览内容 |
| --- | --- |
| SQL 或 DuckDB 源块 | 当前代码块，点击「运行」才执行 |
| `#+MUSEUM_INTERACTIVE:` 行或对应表格 | 表格实验，连接实验读取两张表 |
| `#+MUSEUM_LAB:`、所属标题或本节正文 | 当前章节声明的实验，不向父标题或子章节查找 |

在 `#+MUSEUM_LAB:` 行也可用 `M-x org-museum-interactive` 选择预览。预览时只向本地预览进程发送当前标题的 CUSTOM_ID 和该行声明，复用发布器对类型、输入和预期结果的校验。每节限一个实验。预览不检查整篇笔记是否符合所有发布条件。

## V1.1 实验分支 · 两种流水窗口

在高级窗口函数的 F10 源块中运行 `M-x org-museum-interactive`，选择「对照上一段 ROWS 窗口」。该操作只给 F10 增加 `:window compare`，再次选择「移除窗口对照」即可撤销。用 `M-x org-museum-interactive-preview` 检查未保存的两条查询。发布后点击 F10 下方的「对照实验」，首次展开才加载 DuckDB-Wasm。

- 初始观察事件 105，时间轴底色表示过去一小时。把 103 从起点前一秒移到起点，观察金额 −50 在两种窗口中是否计入。选择「与 104 同刻」，再切到截至 103，比较同刻流水的去留。快捷按钮恢复以 105 为观察点。
- 本版只接受同一篇文章中相邻的两段原文查询，分别按时间及事件编号取最近三笔、按时间取一小时。数据来自虚构员工样例。仅允许修改当前样例倒数第三笔事件的日内时间，不能超出原末笔时间。对照运行原文 SQL 的快照；网页代码编辑器独立运行。会话内最多缓存 12 个已实算时间点，重载即清空。
- 发布器核对共享初始化笔记与网页流水表；无法识别的查询、冲突样例和数据漂移会停用对照，保留正文。原代码块的只读检查和资源限制仍生效。没有脚本时保留静态图、代码与答案。
- 回归命令为 `python test/window_browser.py <本地导出文章的 HTTP 地址> article.png`，依赖 Playwright 和 Chrome。也可以把地址换成高级窗口函数 Org 文件路径，单测本地预览。

## 在 Emacs 中控制 SQL 样例

光标放在 SQL 或 DuckDB 代码块内，运行 `M-x org-museum-interactive`（也可直接用 `M-x org-museum-sql`）。回车切换「仅展示」与「启用网页运行」，也可以从菜单选择样例数据、恢复自动匹配、设置或取消预期主键冲突。只改源块起始行，不执行 SQL，不自动保存。表格和空行沿用原来的实验操作。

**预览当前 SQL**　光标在代码块内时用 `M-x org-museum-interactive-preview`，或从上述菜单选择「预览当前 SQL」。未保存的修改也可预览。页面打开后点击「运行」，编辑时可用 `Ctrl+Enter` 或 `Command+Enter` 复算。`:run no` 保持仅展示。预览读取当前块并使用网页虚构样例，忽略本地 `:db`、Babel 变量和上一次执行结果。网页修改不写回 Org。

预览需要本机 Python、Node.js 和支持 DuckDB-Wasm 的浏览器。通过标准输入传递当前块，在本机回环地址临时提供页面，不需要 Git 提交或网站发布。下次成功启动任意预览会替换上一次服务，最长运行 10 分钟。修改笔记后重新执行预览命令即可。

`M-x org-museum-sql-check` 静态检查当前笔记，跳到首个参数错误或提示。检查范围包括三种网页参数的重复和非法值、以 ATTACH / INSTALL / SET 开头的本地操作，以及超过 12000 字符的源块。它不检查完整 SQL 语法或实际结果。

`M-x org-museum-source-sync-now` 中勾选笔记后按 `C-c C-c`，发布确认前自动检查选中的已保存 Org 文件。参数错误会指出文件与行号并停止本次提交。提示随原确认一起显示，不另加确认步骤。确认后，发布器把选中的快照与 Git 基线逐篇比较，在本机无头 Chromium 中用独立的 DuckDB-Wasm Worker 试运行新增或修改的网页 SQL。只移动代码块、修改正文、删除代码块或标记 `:run no` 不触发执行。草稿转为发布会检查全部可运行块。修改数据集或错误预期也会重新检查。

运行失败、超时或未触发指定主键冲突时停止推送，按提示中的文件名和起始行预览修正。只验证可执行性和明确声明的错误预期，不判断业务结果。需要本机 Node.js、Python Playwright 与 Chromium。直接 Git 推送不经过此检查。维护者可用 `python test/sql_delta.py` 运行隔离测试，Emacs 未加入 PATH 时用环境变量 `EMACS` 指定可执行文件。

通过 museum_pipeline 发布时，普通 sql 和 duckdb 源块会按 FROM 或 JOIN 引用的已登记表名自动绑定示例数据。只有点击“运行”才会加载数据，结果旁显示数据集名。每次运行使用独立 DuckDB-Wasm 内存数据库，编辑草稿不修改 Org 文件，也不会重新选择数据集。

```org
#+begin_src sql
SELECT name, salary FROM demo_employees ORDER BY id;
#+end_src

#+begin_src sql :dataset employees
SELECT count(*) FROM demo_events;
#+end_src

#+begin_src sql :run no
SELECT * FROM account;
#+end_src
```

- 默认自动匹配单个数据集。显式 `:dataset` 优先，适合希望在草稿中改查同组表的示例。
- `:run no` 优先级最高，保留格式化展示、折叠和复制，关闭正文的编辑和运行。请将参数直接写在源块起始行上。
- `employees` 包含 demo_employees、demo_salary_history、demo_events、demo_dirty、demo_nested。`accounts` 包含 account、transactions。`fiat` 包含 users、fiat_transactions、crypto_transactions、exchange_rates。`students` 包含 students、classes。`customers` 和 `orders` 分别提供 customers 和 order_stage_history。
- 在 [datasets.org](resources/labs/datasets.org) 中维护虚构数据，表结构由发布器校验。不要写入真实个人资料。新增表、字段或 SQL 函数需要同步审查白名单。
- 查询仍受函数白名单限制。自动匹配仅识别常见的未加引号的表引用，不推断跨组查询。

### 在同一个代码块里比较执行结果

普通 SQL 代码块可用分号分隔最多 12 条语句。直接点击一次“运行”，每条查询按顺序显示自己的结果。字符串和行注释中的分号不会拆分语句。

```org
#+begin_src sql
CREATE TEMP TABLE demo_copy AS
SELECT id, salary FROM demo_employees;
SELECT salary FROM demo_copy WHERE id = 1;
UPDATE demo_copy SET salary = salary + 500 WHERE id = 1;
SELECT salary FROM demo_copy WHERE id = 1;
#+end_src
```

上例先返回 5000，再返回 5500。重复点击会从原始数据重新开始，不会累加。可将 UPDATE 放在 BEGIN 与 ROLLBACK 之间，观察第二次查询的结果。

- 脚本使用独立的内存数据库。只允许修改同一块内创建的临时表。表名建议使用 demo_ 或 tmp_ 加小写字母和下划线。CREATE TABLE 和 CREATE VIEW 在这里按临时对象处理。
- 仅支持白名单中的建表、查询、增删改、事务和部分教学语法。禁止挂载数据库、访问外部文件、安装扩展或修改数据库设置。既有交互实验的 SQL 输入仍限单条只读查询。
- 先校验整段。校验失败时不执行任何语句。运行中遇错停止，保留先前结果。每次执行限时 5 秒，每个结果最多 150 行、16 列。手动停止或超时会销毁本次数据库。

### 验证主键冲突

将以下代码放进同一个 Org 块，点击「运行」。只有最后一次插入触发 DuckDB 主键重复错误时，结果才显示「符合预期」。

~~~org
#+begin_src sql :expect-error duplicate-key
CREATE TABLE demo_ids (id INTEGER PRIMARY KEY);
INSERT INTO demo_ids VALUES (1);
INSERT INTO demo_ids VALUES (1);
#+end_src
~~~

点击「编辑」，把最后一个 1 改为 2 再运行，会显示「未触发预期」。改为 NULL 则显示实际错误。普通 SQL 块无需填写预期，使用 `:run no` 可以关闭运行。

### 读取内存样例

```org
#+begin_src sql
SELECT * FROM read_csv('fixtures/users.csv');
SELECT * FROM read_parquet('fixtures/users.parquet');
#+end_src
```

两个文件使用同一组虚构用户。普通 SQL 不加载扩展。运行涉及 JSON、命名时区与当前时间、Parquet 或 Excel 的正文代码块时，站点自动加载对应的 DuckDB 官方签名扩展，无需填写额外参数或手动安装。

```org
#+begin_src sql
SELECT * FROM read_xlsx('fixtures/employees.xlsx', sheet = 'Employees');
SELECT * FROM read_xlsx('fixtures/employees.xlsx', sheet = 'SalaryHistory');
#+end_src
```

Excel 示例根据 Org 样例按需生成工作表。DuckDB 每次 COPY 写一张表，因此同一逻辑路径的两张工作表分别使用独立内存工作簿。支持指定教学区域、表头和文本选项。显式 `LOAD excel` 或 `LOAD parquet` 可查看引擎实际加载状态。

同样支持员工 CSV、错误行检查、按月薪资 CSV 和部分 COPY 回读示例。只接受预设的路径、字段及选项。工资文件通配符固定展开为 08、09、10 三个月。不支持自选文件、本机路径和远程 URL。内存文件随本次运行销毁。

JSON 示例支持类型转换、校验、提取、遍历及登记的内存文件。ICU 会话采用 UTC。下例先把上海当地时间转换为绝对时刻，再显示为 UTC 时钟时间，结果为当天 01:00。

```org
#+begin_src sql
SELECT json_extract('{"a":1}', '$.a');
SELECT (TIMESTAMP '2026-10-01 09:00:00' AT TIME ZONE 'Asia/Shanghai')
       AT TIME ZONE 'UTC';
#+end_src
```

SQL 模块和引擎初始化失败时，各自动重试一次。加载中可随时停止。语句发出后不再自动重试。

维护时请同步更新 [扩展版本及来源](resources/labs/extensions/README.md)、发布清单和测试。扩展与引擎版本及平台必须一致。

## Org 表格单元格换行

表格每行仍写在同一个物理行里；需要明确分行时，在单元格中使用 Org 原生导出片段：

```org
| 项目 | 说明 |
|------+------|
| 步骤 | 第一行@@html:<br>@@第二行@@html:<br>@@第三行 |
```

网站会将它渲染为同一单元格内的三行。也支持 `@@html:<br/>@@` 和 `@@html:<br />@@`。无需开放任意 HTML，也不必把一个单元格拆成多条表格记录。

此例外仅限以 `|` 开头和结束的表格行中的上述无属性片段；HTML 属性、其他标签、表格外的 HTML 片段和 HTML 导出块仍被拒绝。直接写 `<br>` 不等于 Org 导出片段，不能用来实现换行。代码/示例块保持原样。现有笔记不会自动插入换行标记，Markdown/AI 渲染的 HTML 限制也不改变。

渲染后的正文表格右上方提供“复制表格”按钮，动态插入的相关文章及 Markdown 表格也支持。支持 HTML 剪贴板的应用可保留表头、单元格分行与合并关系；同时提供带引号转义的 TSV 纯文本，公式按显示文本保留，不额外改写。剪贴板权限或格式不可用时依次回退到纯文本及浏览器传统复制；失败会明确提示。按钮支持键盘，并在打印时隐藏。图片中的表格不属于可复制的 HTML 表格，不进行 OCR。

## 搜索焦点显示

搜索输入框使用外层容器的焦点提示，避免输入框内外重复描边；全局焦点样式作为默认值，不强制覆盖组件规则。清空按钮、链接等独立控件仍保留键盘焦点提示。

文章页也只保留外层焦点提示。输入时下拉显示该页已导出笔记目录中的标题匹配，无需额外请求整份正文索引；支持鼠标、↑↓ 选择、Enter 打开、Esc 关闭与输入法组合状态。直接回车（未选择建议）或点击“搜索全部内容”仍进入首页全文搜索；无匹配有明确提示。窄屏下拉框保持在视口内。

## 查询结果与批量展开

完整的 Unicode 框线查询结果导出为真正的 HTML 表格，列位置由表格布局决定，不再依赖中英文字宽与补齐空格；普通文本、混合输出和不完整框线仍保留原样。此处理不执行查询，也不修改数值或公式。

文章顶部“专注阅读”右侧提供“全部展开”，可一次展开本文代码块，再点击“全部折叠”收起。阅读视图与 Org Mode 视图均支持，首次打开仍默认折叠；单独展开、复制和键盘操作保留。

本地 Emacs 的表格/框线结果应使用同一中英文等宽字体。现有结果可用 `M-x revolt/org-align-box-results` 整理；当前字体配置还在 DuckDB 输出插入前按显示宽度整理完整框线结果，不执行或重写 SQL。

## 正文音视频

独占一个段落的 MP3、WAV、OGG、M4A、MP4、WebM 链接可直接播放；本地附件沿用原有资源导出流程，发布附件仍限制为 20 MiB。浏览器能否解码取决于文件使用的编码。

音频默认在全站共享播放：文章中点击歌曲后，底部显示迷你播放栏，正常切换笔记、首页、时间线等页面时音乐继续播放。文章只保留简洁入口；点击播放栏可展开音量、倍速、播放队列、顺序播放、单曲循环和随机播放。队列从实际笔记中发现音频，不添加演示歌曲；在另一标签页播放时，旧标签页会暂停，避免声音重叠。

滚动正文超过 24 像素、切换站内页面或离开标签页时，播放栏会自动收起；操作完整播放面板时不触发自动收起。播放栏右侧向下箭头也可手动收起为右下角“音乐”入口，收起不暂停、不重载音频，正文恢复完整高度。点击入口恢复播放栏；收起选择在当前标签页内保留，刷新后仍保持收起且暂停。真正的“停止播放”位于展开面板中，会停止并归零，与收起分开。

展开面板保留拖动和键盘调整进度、加载/失败反馈、重试及“系统控件”回退，支持浏览器提供的 Media Session 控制。刷新恢复队列和位置但保持暂停，需要手动继续；关闭网页、离开网站或退回开始播放前的完整页面会话，不能保证不断播。安卓后台与锁屏行为取决于系统和浏览器，不能保证被系统回收后仍播放。

连续播放在 HTTP(S) 站点中使用常驻音频层与同源阅读框架，保留各页面原有脚本、链接、筛选和播放会话内的前进后退。本地 `file://` 导出仍使用独立音频控件；未启用 JavaScript 时仍显示原生控件。音频默认不自动播放、不预载文件。

独立段落中的 YouTube 视频链接（watch、youtu.be、embed、shorts、live）和 B 站完整 BV/av 视频链接会显示官方播放器，支持时间点和 B 站分 P。同一正文中的同一视频只嵌入一次，原始引用链接保留。播放器不自动播放，支持全屏和窄屏阅读；正文阅读快捷键不会抢占音视频控件。

第三方播放受网络、地区、登录及发布者的嵌入权限限制，可使用播放器下方的原始链接打开源站。B 站 `b23.tv` 短链请先展开为完整视频地址；站点不会通过非官方代理解析或转存平台视频。

## AI 中心与笔记分析

先在 LM Studio 加载 **Gemma 4 E2B**。然后在 Emacs 中运行
`M-x org-museum-ai-center-open`（或在 Org Museum 笔记中按 `C-c w A`）。
请使用 Emacs 新打开的本机 AI 中心页面；直接双击 `dist/ai-center.html` 打开的
`file:///` 页面只能阅读已公开的经验，不能执行 AI 操作。

本机页面的主流程是 **选择多篇资料 → AI 流式分析 → 选择推荐方向 →
多轮深挖 → 预览并确认沉淀**。每轮回答完成后，AI 根据已选资料、前面的分析和
整轮对话推荐有来源依据的下一步；也可在输入框中自由追问。会话保存在本机私有的
`.org-museum-ai-sessions.json` 中，重新打开页面后可继续。来源笔记发生变化时，
请开始新一轮分析。队列、关系、失败模式、知识组合、知识缺口和全库巡检仍在
「更多工具」中。若提示模型未加载，回到 LM Studio 加载模型后重试。

讨论按轮次显示为可折叠时间线；目录可跳转到任一问题，回答下方单独列出引用与
参考笔记。新回答完成后，AI 优先给出有本轮回答依据的精简结论，可一键收录；
旧回答也可点「收录此回答」。收录会把原问题、前文上下文、来源及
版本、完整回答、可编辑结论和收录时间保存到本机私有的
`.org-museum-ai-captures.json`。在「已收录结论」中可按问题、结论和来源检索，
修改分类及结论，回到原讨论继续，或引用到当前会话的下一次提问。收录不会直接
修改或公开 Org 笔记；需要写入原笔记时仍使用下方的预览和确认流程。

值得沉淀的结论、经验、方法和待办由 AI 提议，先核对或编辑内容及写入目标，
再明确确认。确认后会追加到目标原笔记的「AI 协作沉淀」章节；待办使用 Org TODO，
来源和待验证状态一起写入。已公开的原笔记按原有发布规则公开新增内容。
确认前的完整对话、推荐及草稿只留在本机，不进入公开导出。
正文页的 AI 侧栏默认隐藏，通过 `Ctrl+I`（macOS 为 `⌘I`）手动调出，`Esc` 收起。
正文不再显示悬浮 AI 按钮；刷新、打开其他笔记或从浏览器历史返回时，侧栏均重新收起。
左侧目录默认收起，鼠标悬浮、键盘聚焦或点击可打开。
窄屏上两侧抽屉一次显示一个，避免挡住彼此。`C-c w a` 仍直接分析 Emacs 中的当前笔记。

正文和关联全文中的代码块默认收起，始终提供展开/收起和复制操作；
展开后自动换行，复制保留原始代码与缩进，打印时显示完整代码。
代码区使用统一的单层边框、13px 字号和适配深浅主题的语法配色。

网页 AI 操作固定使用本机 LM Studio 中已加载的 `google/gemma-4-e2b`。
断开本机服务后，公开站点的 AI 中心仅展示已确认并允许公开的经验；
原始分析、队列、候选与完整巡检结果不进入导出文件。
经验和关系必须经过来源预览及明确确认；AI 不会自行改写原 Org 正文。
退出时运行 `M-x org-museum-curation-server-stop` 使本机会话失效。

多篇笔记分析使用统一的并发批次：每篇笔记是一个独立任务，默认最多同时运行 2 个
Worker；内容哈希未变化的笔记直接复用私有分析。单项请求超时后最多自动重试 2 次，
批次页面显示排队、运行、完成和失败进度，并支持暂停、取消和查看日志。所有笔记完成
后才生成汇总、去重和冲突提示；用户确认的建议会在重新检查来源版本后按笔记顺序串行
写回，分析阶段不会修改 Org 原文。

## Knowledge runtime (Phase 0–6)

Saving an Org Museum note still updates its ordinary index. It also records a
content hash in a private dirty queue; saving never calls a model. The default
`org-museum-knowledge-work-mode` is `assist`. Choose `manual` to keep all AI
work behind explicit commands, or opt into `auto` for one analysis request at a
time after idle time. Use `org-museum-ai-set-mode` to switch modes and
`org-museum-ai-pause`, `org-museum-ai-cancel`,
`org-museum-ai-queue`, and `org-museum-ai-queue-clear` to control the worker.

`org-museum-analyze-current`, `org-museum-analyze-dirty`, and
`org-museum-analyze-project` perform incremental analysis. They use the local
LM Studio server at `127.0.0.1:1234` with `google/gemma-4-e2b` by default.
Load that model in LM Studio before analyzing. If unavailable, the item remains
queued and ordinary writing and reading continue. Use
`org-museum-knowledge-select-backend` to explicitly select another configured
gptel backend; there is no automatic cloud fallback.

`org-museum-recall` ranks indexed notes and confirmed past experiences for a
question. After a real task, run `org-museum-settle-task` from its source note.
The preview asks for explicit confirmation before an experience is stored and
included in its exported page. Only confirmed experiences enter public HTML,
which is still checked by the existing publish privacy gate. AI analyses and
the queue stay in the private `.org-museum-knowledge.json` and
`.org-museum-ai-state.json` files; neither changes original Org content.

For a recurring pitfall, open the saved source Org note and run
`org-museum-record-failure` (`C-c w F`). Select a relevant passage first; if it
contains an Org `#+RESULTS:` block, the record notes that the result is present
in the source. Otherwise its verification is labeled user confirmed. Fill in
the problem, cause, failed attempt, working fix and scope, then review the
source line, excerpt and SHA-256 in the preview. Only an explicit “沉淀并公开”
confirmation stores and publishes it. The private derived record keeps the
excerpt and provenance; public pages show the approved explanation and source
location, not the excerpt. Changing the original note's content makes its old
record ineligible for public display until reviewed again.

On opening another Museum note, a single idle check can remind you of a
similar historical Failure Pattern or a confirmed older experience with a
failed attempt. This check uses local text overlap and
never calls a model. `org-museum-recall` puts matching failure patterns ahead
of ordinary experience and shows cause, failed attempt, fix, verification,
scope and source. Set `org-museum-knowledge-reminder-min-score` higher to make
reminders more selective.

Semantic relations build on existing `#+MUSEUM_RELATION: target-id | label`
annotations. Explicit labels such as 前置依赖, 启发影响, 属于, 支持 and 矛盾
retain their Org note as provenance. From a saved source note, select a passage
and run `org-museum-relate-current` (`C-c w m`) to confirm a private typed
relation to another indexed note. The preview shows both source versions and a
confidence from 0 to 1. Confidence is a recall ranking weight, not a measured
probability. The relation is suspended when either note changes; the source
Org text and the site's public graph are not rewritten.

`org-museum-recall` uses one-hop, source-backed relations to rank relevant
notes and confirmed experiences, and shows relation type, confidence and
provenance. Run `org-museum-relations` (`C-c w M`) to inspect effective and
stale relations plus possible contradictions: opposing support/conflict links,
two-way dependencies, or different confirmed fixes for the same problem and
scope. These are review prompts, not automatic judgments. Use
`org-museum-relation-remove` (`C-c w X`) to withdraw a confirmed private
relation; edit an Org annotation in its source note to change that annotation.

Run `org-museum-context-graph` (`C-c w G`) from an Org note to see a temporary
local graph. With a prefix, enter the current task; the current heading becomes
a tutorial section node when available. From outside a Museum note, enter a
task and the view selects its closest indexed note. The default view includes
one hop of linked or confirmed relations, plus current confirmed experiences,
failure records, and a clearly marked unverified analysis summary. Press `x`
for a second hop, `c` to collapse, `n`/`p` to switch nodes, `g` to refresh,
`o` to open the selected source, or `e` to reveal its private evidence. Select
nodes with the text buttons below the visual graph. The graph is capped and
built from current source versions, and exists only in Emacs; it is not stored
or published.

Phase 5 adds `org-museum-derive-current` (`C-c w D`). From a saved note, select
a useful passage if needed, enter the current task, and choose a second indexed
note. Linked and task-relevant notes appear first. The command sends two short,
source-backed passages to the explicitly selected gptel backend; by default
this is only local Gemma 4 E2B. It asks for one new, falsifiable combination and
a verification plan. It never runs on save or in the auto analysis worker.

The generated proposal is a **private AI inference** with both source files,
lines, excerpts and content hashes. Use `org-museum-derived-review` to reopen
it. Press `a` to confirm that it is useful, `r` to reject it, `o` to open the
first source (prefix `o` for the second), or `t` to retry an unconfirmed
proposal. If Gemma is not loaded, the task is saved with an actionable error
and remains available for retry. `org-museum-derived-cancel` stops an active
request. Confirmed combinations appear in private recall and the local context
graph while both source versions remain current; unconfirmed and stale ones do
not. From a saved Org note, select a nonempty `#+RESULTS:` block and run
`org-museum-derived-verify` to attach the recorded execution result. This
distinguishes a model inference, a user's confirmation, and an existing
recorded result; it does not rerun the code. Changing the result note removes
the verified label. All proposals live in `.org-museum-derived.json` and stay
out of public site exports. Original Org text is never rewritten.

Phase 6 adds `org-museum-knowledge-gap` (`C-c w ?`). Enter a current task or
learning goal. The first view checks at most six relevant indexed notes without
calling a model. It shows a few evidence gaps, each note's observable maturity
(source, connections, recorded results, confirmed cases), and reuse signals.
These are review prompts based on available records, not judgments about truth
or a numeric value score. Press `a` in that view to ask the explicitly selected
model to review the local evidence. Gemma 4 E2B is the default local model;
the request cites only the shown source IDs and yields at most three private,
unverified suggestions. An unavailable model leaves a retryable report.
`org-museum-knowledge-gap-cancel` stops an active model review. Reports are
stored in `.org-museum-gap.json`; a source change suspends old suggestions.

Run `org-museum-deep-scan` (`C-c w S`) only when you want a full-library
governance check. It rebuilds the index, then reads source files in small,
cancellable batches. The report covers exact duplicates, possible conflicts,
isolated notes, stale derived records, low-confidence relations, promising
linked pairs, unverified conclusions, task-relevant evidence gaps around
frequently referenced notes, and legacy dirty jobs. It shows at most twelve
priority review items; press `c` to cancel or run
`org-museum-deep-scan-status` to reopen progress or the latest report. Deep
Scan itself makes no model request, does not edit Org files, and does not
publish its findings.

A static Org reading system with a unified bookshelf shell, warm-paper article
pages, explicit relationship reading, a D3.js knowledge graph, and Zen mode.

**Version:** 2.4.2

## Installation

### Requirements

- Emacs 27.1 or later
- Org Mode (built into Emacs)

### Using straight.el

```elisp
(straight-use-package
 '(org-museum :type git :host github :repo "lovemoganna/org-museum.el"))
```

### Manual Installation

1. Clone the repository:

```bash
git clone https://github.com/lovemoganna/org-museum.el.git
```

2. Add to your Emacs configuration:

```elisp
(add-to-list 'load-path "/path/to/org-museum.el/")
(require 'org-museum)
```

### Stable Source and Canonical Local Checkout

The remote Git tag `v2.4.2` is the stable source of truth. On this workstation,
the canonical runtime checkout fetched from that remote is:

```text
C:/Users/luoyu/AppData/Roaming/.emacs.d/org-roam
```

The Emacs configuration uses `:straight nil` and adds that directory with
`:load-path`. Do not maintain a second live copy or continue development on a
rollback checkout. Before treating a local revision as stable, fetch it from
the remote, reload it in Emacs, and verify the loaded implementation with:

```elisp
(symbol-file 'org-museum-export-all 'defun)
```

The returned path must be under the canonical checkout above, and the local
file hash must match the fetched remote revision. The legacy `load.el` entry
point delegates to the same Emacs configuration rather than defining another
wiki root or package source. Older versions are recovery artifacts only.

## Quick Start

### 1. Set Up Your Wiki Root

```elisp
(setq org-museum-root-dir "~/my-wiki/")
```

### 2. Create Your First Page

Create an `.org` file in your wiki root:

```org
#+TITLE: My First Page
#+CREATED: [2026-01-01]
#+FILETAGS: :intro:

Welcome to my wiki! This is a paragraph.

** Section One

More content here.

*** Subsection

- Item one
- Item two
```

### 3. Build the Wiki

```elisp
M-x org-museum-export-all
```

Interactive export and publish commands return immediately and run in one
isolated background Emacs process. This keeps editing, completion, navigation,
and other commands responsive; jobs are serialized so two exports cannot race.
Use `M-x org-museum-background-status` to inspect the active or most recent
job. After a successful full export, the parent Emacs opens the configured page
in the browser; after a successful publish sync, it opens the synchronized
directory in the platform file manager. Failed jobs open neither, so stale
results are never presented as current. Programmatic calls remain synchronous
so scripts can detect failure and preserve transactional rollback behavior.

Or programmatically:

```elisp
(org-museum-export-all)
```

### 4. Inspect or Reopen

```elisp
M-x org-museum-status
M-x org-museum-dispatch
```

A full export opens `index.html` by default.  Set
`org-museum-open-page-after-export` to `graph` to open the graph instead, or to
`nil` to leave the browser untouched.

### 5. Publish with GitHub Pages

Publishing is deliberately split into two reviewable stages:

```elisp
M-x org-museum-publish-sync    ; export, privacy-check, and update the local mirror
M-x org-museum-publish-deploy  ; commit managed files, push, and configure Pages
```

Configure a dedicated checkout outside the Wiki root:

```elisp
(setq org-museum-publish-directory "~/org-notes/")
(setq org-museum-publish-repository "your-account/org-notes")
(setq org-museum-publish-branch "main")
(setq org-museum-publish-remote "origin")
```

Exported page URLs preserve the Org source directory and filename spelling.
On Windows, export and publish sync repair old directory casing, and deployment
reconciles case-only renames in the Git index. Before pushing, deployment checks
local HTML links against the exact-case publish manifest, so a link that works
only on Windows cannot silently become a GitHub Pages 404. This also covers
Unicode filenames, encoded links, query strings, and page fragments.
Previously published case variants remain compatible URLs with the same current
page content; they are derived from Git history rather than individual page rules.

Deployment preserves existing repository-local Git author settings. If either
author field is missing, Org Museum derives it from the authenticated GitHub
account (using a GitHub noreply address) and writes it only to this publish
checkout. Optional explicit fallbacks are available without changing global
Git configuration:

```elisp
(setq org-museum-publish-git-user-name "Your GitHub Name")
(setq org-museum-publish-git-user-email "12345+account@users.noreply.github.com")
```

The normal sync is conservative. If an exported page contains a Windows path,
UNC path, local `file:///` reference, or another detected local value, its
public candidate is replaced with a neutral placeholder and `*Org Museum
Privacy Report*` opens with the source Org file, line number, matched text, and
a suggested repair. Non-HTML text resources with findings are omitted. The
detailed report stays in Emacs; the managed status file contains only safe
relative filenames.

When you intentionally need a byte-for-byte local mirror, use the separate
high-risk workflow:

```elisp
M-x org-museum-publish-sync-full
```

This command never silently removes or rewrites selected exported content. It
requires entering exactly `COPY PRIVATE EXPORTS` before queuing the isolated
job. The background log then records the effective sharing scope, files to
add/overwrite/delete, unknown hash baselines, conflicts, and every privacy
finding. A conflict means a managed file was manually changed after the last
sync; the command stops with zero changes rather than overwriting or deleting
that edit. An incorrect or cancelled confirmation leaves the old mirror
untouched.

Full-sync scope and decisions are controlled by a local policy that is never
copied into the publish checkout:

```elisp
(setq org-museum-publish-policy-file
      (expand-file-name "org-museum-publish-policy.json"
                        user-emacs-directory))
```

```json
{
  "schemaVersion": 1,
  "include": ["index.html", "timeline.html", "graph.html", "related.html", "pages/**", "resources/**"],
  "exclude": ["pages/private/**"],
  "authorizations": [],
  "detectors": [
    {
      "name": "internal account marker",
      "regexp": "ACCOUNT-[0-9]+",
      "group": 0,
      "suggestion": "Replace it with a public example."
    }
  ]
}
```

Missing policy means the complete export tree, with no exclusions or
authorisations. You can resolve each finding in one of three explicit ways:

- edit the source and re-export until the finding disappears (`fixed`);
- exclude its published relative path so the file is absent (`excluded`);
- use the preview button to authorise that exact content (`authorized`).

An authorisation stores a SHA-256 fingerprint, relative paths, reason, and time;
it never stores the matched private text. The fingerprint includes the source
line context and occurrence number, so changed content or context automatically
becomes `unresolved` again. Preview buttons can open the source line, exclude a
file, authorise or revoke one exact finding, edit the policy, and rerun the
review. Full sync with unresolved findings still updates the local raw mirror,
but writes `review-required`; only a review with every finding fixed, excluded,
or authorised writes `ready`.

Deployment refuses both `blocked` and `review-required` before running Git or
GitHub commands. For a full-sync candidate it additionally rechecks the policy
digest, manifest SHA-256 values, sharing scope, candidate digest, custom rules,
and every exact authorisation. Editing status JSON, changing policy after sync,
adding a managed-namespace file, or modifying a reviewed candidate therefore
requires another full sync. A version-1 manifest has no hash baseline; its first
full-sync migration is shown as “baseline unknown,” then writes schema version 2
hashes for future conflict detection.

The first ready deploy shows the public repository name and asks before creating
it with the authenticated GitHub CLI. Later deploys refuse unexpected
uncommitted files, remote-ahead or diverged history, and symbolic links. Only
files recorded in the publish manifest are staged; repository-owned files such
as `CNAME` and `README.md` are preserved. The local export-only
`.org-museum-manifest.json` and the detailed privacy report are never published.
The dangerous full-sync operation is available through `M-x` and both command
panels as “Full Sync / Review Sharing”; it intentionally has no default key
binding.

## Project Structure

```
my-wiki/
├── dist/                  # Generated, reproducible site output
│   ├── pages/             # Page HTML files
│   ├── resources/         # CSS, JS, fonts, and icons
│   ├── assets/            # Content-addressed article assets
│   └── assets.json        # Asset metadata and per-page references
├── .org-museum-index.json # Generated index cache
└── *.org                  # Your Org Mode source files
```

## Core Concepts

### Tags and Organization

Use `#+FILETAGS:` to categorize pages:

```org
#+FILETAGS: :category:subcategory:
```

### Internal Links

Link between pages using standard Org Mode links:

```org
[[file:another-page.org][Another Page]]
[[id:UNIQUE-ID][Link by ID]]
```

Relative `file:` links are resolved from the source Org file. Links to indexed
Org pages become Wiki page URLs. Other `file:` and `attachment:` resources are
validated, de-duplicated by SHA256, copied into `dist/assets/`, and rendered by
MIME kind. Downloadable HTTP(S) asset URLs are cached privately on first build.
If a remote file cannot be fetched, its original link remains in the page and the
export reports its source location; missing local files still fail validation.
Ordinary web pages remain normal links. Org source files are never rewritten.

Images use lazy loading and the existing lightbox. Video and audio use native
players with `preload="none"`; PDFs and other files use accessible attachment
cards. Articles with embedded media also receive a compact **资源** download list;
files already shown as download cards are not listed twice. Downloads retain
their original filenames. Run
`M-x org-museum-refresh-remote-assets` to explicitly refresh locked URL content.

Article reading actions remain available on small screens: return to the current
search, graph, timeline or related-reading selection; copy a clean page/section
URL or an Org Wiki reference; and toggle focus mode. Image previews provide
previous/next navigation, an original-image link, Escape to close, and focus
restoration. Search results support Enter and the up/down arrow keys.

Index discovery excludes generated export directories and the project-relative
`.git`, `.cache`, `node_modules`, and `output` directories. Customize
`org-museum-scan-excluded-directories` if one intentionally holds source notes.
Changing scan scope or deleting a source invalidates the cached index.

### Optional Page Metadata

```org
#+WIKI_STATUS: draft
#+DESCRIPTION: A short maintenance summary for the health report.
```

Drafts remain searchable and receive a visible badge. `DESCRIPTION` is optional;
missing values are reported by `M-x org-museum-status` but never written back to
the Org source automatically.

### Backlinks (Linked From)

`org-museum.el` automatically tracks which pages link to which. Every page displays a **Linked From** section showing its incoming links.

### Graph Visualization

The wiki includes a live D3 force graph (`graph.html`) showing:

- Org-backed links and edited graph relations with their type, label, direction, weight, and line style
- Category-coloured nodes sized by real relationship count; drag, zoom, one-hop focus, expansion, and fit
- Node and edge inspectors, with direct relationship editing through the authenticated local service
- One-click 2D/3D switching over the same graph data, with 3D orbit, zoom, and node dragging
- Random switching between force, hierarchy, ring, and grid layouts without changing relationships
- A separate **待连接** view for notes without graph relationships

Run `M-x org-museum-graph-open-live` (or `G` in the Museum command panel) to
open the authenticated editable graph. The exported `file:///` page remains an
interactive, read-only view. The 2D/3D switch preserves the selected node,
relationship filter, category filter, and search query. In 3D, drag the empty
canvas to rotate and use the mouse wheel or zoom buttons to change scale.

The main index (`index.html`) includes a small local graph for each page's immediate neighbors.

## Configuration

### Customization Options

| Option | Default | Description |
|--------|---------|-------------|
| `org-museum-root-dir` | `nil` | Root directory of your wiki |
| `org-museum-export-dir` | `"dist/pages"` | Page export location |
| `org-museum-shared-export-dir` | `"dist"` | Shared site output location |
| `org-museum-assets-subdir` | `"assets"` | Content-addressed asset directory below the shared output |
| `org-museum-asset-cache-directory` | Emacs user cache | Private locked cache for remote assets |
| `org-museum-asset-large-file-threshold` | `104857600` | Warning threshold for large assets in bytes |
| `org-museum-publish-directory` | `nil` | Dedicated local Git checkout for the public site |
| `org-museum-publish-repository` | `nil` | GitHub target in `OWNER/REPOSITORY` form |
| `org-museum-publish-branch` | `"main"` | GitHub Pages source branch |
| `org-museum-publish-remote` | `"origin"` | Git remote used for publishing |
| `org-museum-css-file` | `"resources/org-museum.css"` | CSS file path |
| `org-museum-open-browser-after-export` | `t` | Auto-open browser after export |
| `org-museum-open-page-after-export` | `index` | Page opened after export: `index`, `graph`, or `nil` |
| `org-museum-open-publish-directory-after-sync` | `t` | Open the synchronized publish directory after interactive sync |
| `org-museum-auto-reload-before-export` | `t` | Reload the authoritative source when the loaded runtime is stale |
| `org-museum-default-language` | `"zh-CN"` | HTML language when `#+LANGUAGE` is absent |
| `org-museum-local-graph-neighbour-limit` | `12` | Max neighbors in local graph |
| `org-museum-clean-stale-html-on-full-export` | `nil` | Delete stale page HTML only after a successful full export |
| `org-museum-category-label-alist` | `nil` | Display-only category labels, such as `Sql` → `SQL` |

Run `M-x org-museum-preview-stale-exports` to inspect stale page HTML before
enabling automatic cleanup. Cleanup is limited to ordinary `.html` files under
the configured page export directory and is refused for empty indexes or
symbolic links.

### Example Configuration

```elisp
(use-package org-museum
  :straight (org-museum :type git :host github :repo "lovemoganna/org-museum.el")
  :custom
  (org-museum-root-dir "~/wiki/")
  (org-museum-export-dir "output/pages")
  (org-museum-shared-export-dir "output")
  (org-museum-publish-directory "~/org-notes/")
  (org-museum-publish-repository "your-account/org-notes")
  (org-museum-css-file "themes/custom.css")
  (org-museum-open-browser-after-export t)
  (org-museum-open-page-after-export 'index)
  (org-museum-clean-stale-html-on-full-export t)
  (org-museum-category-label-alist '(("Sql" . "SQL") ("lisp" . "Lisp")))
  :config
  ;; Add your custom key binding
  (define-key org-mode-map (kbd "C-c w") #'org-museum-export-all))
```

## Exported HTML Features

### Unified Index Filters

Search, topic, and publication status share one filter state. Static URLs can
restore that state using `q`, `category`, and `status` query parameters, for
example `index.html?category=Sql&status=draft`. Search includes exported H2-H4
headings and links directly to the best matching section.

### Local Reading State

Qualified visits are stored locally in IndexedDB (`org-museum`, version `1`). A
visit qualifies after 30 seconds of focused reading or 3% progress. No article
body is stored or uploaded, and the continue-reading section is hidden when
IndexedDB is unavailable.

### Stable Sections and Current Runtime

Exported H2-H4 headings use deterministic `section-…` anchors.  Explicit
`CUSTOM_ID` or heading `ID` values still take priority, so saved reading
positions and cross-page section links survive repeat exports.

Before any page, graph, or full export, Org Museum compares the loaded Elisp
digest with its authoritative source. A manually loaded workspace remains
authoritative even when a Straight rollback clone exists; a Straight-loaded
runtime continues to prefer its repository source over build or link copies.
A stale runtime is reloaded once before any index or HTML is written. Use
`M-x org-museum-reload` to refresh explicitly and `M-x org-museum-status` to
inspect both paths and hashes.

All browser code is deployed as content-versioned local resources.  D3,
Highlight.js, CSS, and generated page runtimes are required bundled assets;
export fails clearly when one is missing and never downloads a CDN fallback.

### System and Manual Themes

The wiki follows the system's light/dark preference by default and responds
when that preference changes. Open the shared theme menu to choose **跟随系统**
or manually switch light/dark. The preference in
`localStorage["org-museum-theme"]` accepts `system`, `dark`, and `light`;
missing or invalid values use `system`. A manual choice takes precedence until
you select **跟随系统** again. The local startup script applies the preference
before page paint, without a network request.
For default `file:///` browsing, local HTML navigation also carries that value
in an `org-museum-theme` query parameter so each page can initialize its own
storage scope; existing search, filter, anchor, and unrelated browser state is
left intact.

The dark theme includes:

- Shared dark surfaces and semantic text, control, and graph colour tokens
- Syntax highlighting via Highlight.js
- Styled blockquotes, tables, and code blocks

### Org Mode Body View

Use **切换为 Org Mode** beneath an article title to view its exportable Org
body, then **切换为阅读视图** to return. Emacs Org Mode font-lock generates the
syntax spans, including native language highlighting inside source blocks;
the shared light/dark palette keeps these faces readable in either theme.
The source pane preserves indentation and table columns, with optional
**自动换行** and **复制 Org 正文** controls. TOC links also navigate to Org headings.
Source extraction respects excluded headings and drawers and never executes
Babel blocks.

### Zen Mode

Press `z` to toggle Zen mode — a distraction-free fullscreen view for focused writing.

### Scroll Spy

The page automatically highlights the current section in the table of contents as you scroll.

### Tubes (Reading Progress)

A subtle reading progress indicator appears at the bottom of each page.

### Graph Navigation

- Press `g` to open the full-site graph view
- Click or press Space to select a node; double-click or press Enter to open it
- Hover only shows a lightweight tooltip and does not change the URL or selection
- Use the persistent reading panel for summary, dates, tags, incoming/outgoing
  relationships, previous/next navigation, related reading, and timeline context
- Isolated notes stay in the folded **待连接笔记** area by default instead of
  occupying the relationship canvas

Open **布局** to select force, hierarchy, ring, or grid directly, adjust node
spacing, choose vertical/horizontal hierarchy, stop automatic movement, or
reset positions fixed by dragging. Layout preferences are stored locally.
**随机切换布局** selects a different topology each time. Connected components
are arranged independently and packed to fit the canvas; directed cycles are
condensed before hierarchy depth is assigned. Node labels keep a readable
screen size and try multiple positions to avoid nodes and other labels.
All layout changes affect presentation only. 2D/3D use the same graph snapshot
and retain selection, relation filters, and category filters when switching.

The graph preserves the direction of every explicit Org link. Unlabelled links
appear as `显式链接`. To label an existing outgoing link, add repeatable metadata
to the source page:

```org
#+MUSEUM_RELATION: target-page-id | 启发影响
```

This metadata never creates a relationship by itself. Its target must also be
present in an explicit outgoing Org link on the same page; otherwise it is
ignored and listed by the index health diagnostics. The first valid value wins
when labels are repeated or conflict.

Edits made in the live graph are saved as `#+MUSEUM_GRAPH_EDGE:` JSON keywords
in the owning Org note. These records can add a graph relationship or override
an existing link's public type, label, direction, weight, and style. Deleting a
graph edge stores a tombstone in that same note; it removes the edge from the
graph while preserving any original link embedded in prose. The local service
checks the source hash and unsaved Emacs buffers, creates a backup, rebuilds the
index, and returns an updated graph snapshot after each edit. External Org file
changes are picked up while the live graph is open.

Search, category, and explicit focus are bookmarkable:

```text
graph.html?q=ontology&category=Ontology&focus=page-id&view=triage
```

Search updates the current history entry; category and node selection create
history entries so Back and Forward restore the filters and reading panel.
`view` accepts `relations` (default) or `triage`; invalid values fall back to
relationship reading. The graph remains fully local and works from `file:///`
without edit access.

`layout` accepts `force`, `hierarchy`, `ring`, or `grid`; `dimension=3d` opens
the rotatable projected 3D view.

### Timeline Reading

`timeline.html` arranges every indexed note by its first valid `#+DATE`. When a
date is missing or invalid, the file modification time is used and reported by
the index health diagnostics. Creation nodes are shown by default; focusing or
selecting a note reveals its modification point, interval, metadata, summary,
tags, publication state, and explicit incoming or outgoing Org links. The
desktop keeps a stable full-range axis and opens details beside the selected
node, while unrelated nodes and relations recede without changing position.

The view is bookmarkable and works from `file:///` without a server:

```text
timeline.html?q=ontology&category=Ontology&status=published&focus=page-id
```

Below 820px the horizontal chart becomes a month- and date-grouped vertical
time stream. Filters open in a bottom sheet, selected details stay beside their
note, and previous/next controls support continuous reading. Generate only this
page when needed with `M-x org-museum-export-timeline`.

### Relationship Reading

`related.html` lists every explicit Org link in the generated index. Open a
pair with stable, bookmarkable parameters:

```text
related.html?source=source-id&target=target-id&mode=summary
related.html?source=source-id&target=target-id&mode=full
```

Summary mode uses only source material: `DESCRIPTION`, or the first readable
paragraph, up to six first-level exported sections, and two excerpt
paragraphs. Full mode embeds cleaned exported article content and preserves
tables, code, images, anchors, and internal links. No network request, AI
summary, or `fetch` call is used. Missing or invalid IDs return to the relation
index with an understandable empty state.

Generate only the relationship center when needed:

```elisp
M-x org-museum-export-related-reading
```

## Safe Local Curation

Static exports remain read-only. On `file:` and localhost pages, the graph's
**待连接** queue can hand a short relationship request back to Emacs. Public
exports hide the action and contain no loopback token or API route.

The default review path is `org-protocol`:

```elisp
(setq org-museum-curation-mode 'protocol)
```

Use `M-x org-museum-curation-protocol-install-command` to copy, but not run, a
Windows registration command for `C:\v\Emacs\bin\emacs.exe`. The command does
not inspect or overwrite an existing handler; check the registry value first.
`org-museum-curation-protocol-uninstall-command` likewise only copies an
uninstall command.

For an explicitly authenticated local session:

```elisp
(setq org-museum-curation-mode 'loopback)
(setq org-museum-curation-port 0) ; random free localhost port
(setq org-museum-curation-backup-directory
      "D:/backups/org-museum-curation/") ; outside the Wiki root
M-x org-museum-curation-server-start
```

The loopback server binds only to `127.0.0.1`, moves its 256-bit session token
from the URL fragment into session storage, and exposes versioned curation and
AI Center operations. Curation writes require a
fresh SHA-256, a short-lived preview transaction, an explicit second apply,
and a persistent backup. Identity or path changes require another confirmation.
Unknown fields, requests over 64KB, unsaved buffers, stale files, unknown IDs,
unsafe tags, path escape, symlinks, reserved names, and collisions are rejected.
Stop and invalidate the session with `M-x org-museum-curation-server-stop`.

Supported changes are title, `WIKI_ID`, category, publication status, created
date, description, tags, a relative `.org` path under `pages/`, and controlled
relations. Browser-created links live in a marked **Related Notes** section;
prose links outside that section remain manual edits.

## AI Center Model Connections

The AI Center offers **浏览器模型** and **Emacs 后端**. Browser mode works
without Emacs: configure an OpenAI-compatible API base (for example,
`http://127.0.0.1:1234/v1` for LM Studio) or an Ollama base
(`http://127.0.0.1:11434`), read the service's actual model list, and choose a
model or enter its ID. **加载并测试所选模型** sends a short real inference request
to verify readiness. Compatible services must support `/models` and
`/chat/completions`; Ollama uses `/api/tags` and `/api/chat`.

Both modes share the same analysis, conversation, capture library, exploration,
proposal review, relationship, knowledge gap, combination review and scan UI.
Browser mode stores its workspace in IndexedDB, separately for each wiki and
website origin. Select up to 12 published notes; real parallel workers analyze
each source before the combined conversation. Source versions, completed and
interrupted turns, edited captures and original context survive a refresh.
Only explicitly selected published notes are sent to models (20,000 characters
per source, 180,000 total for combined analysis). Private or unpublished notes
remain available only through the authenticated Emacs workspace. API keys stay
in page memory and are excluded from preferences, backups and synchronization.

**本地保存、导出与同步** exports the full workspace JSON or confirmed Org
additions. Import a backup in the authenticated page opened by
`org-museum-ai-center-open`, choose browser mode, and use **预览同步到 Emacs**.
Different ports have separate browser storage, so use export/import to transfer
between the static preview and that page. Explicit confirmation imports sessions,
captures, private relations, reviewed experiences and combination candidates,
and applies confirmed Org additions with backups and rollback. Changed source
versions or newer Emacs edits block conflicting imports. Browser additions stay
local until synchronization; saving locally never claims the original notes were
modified or experiences published. Imported combination claims remain pending
review in Emacs. Browser scan/change detection covers the published export;
Emacs retains access to the underlying files and unpublished sources.
Browser access requires the model service to allow this site's origin (CORS).
For Ollama, configure permitted origins with `OLLAMA_ORIGINS` according to its
[official FAQ](https://docs.ollama.com/faq#how-can-i-allow-additional-web-origins-to-access-ollama).
This mode uses remote or locally served models; it does not download model
weights into the browser. The model connection differs; the knowledge workflows
and explicit review steps are shared.

## Build Pipeline

`org-museum-export-all` performs the following steps:

1. **Scan** — Find all `.org` files in the wiki root
2. **Index** — Build JSON index of all pages and links
3. **Resolve Assets** — Validate Org links, MIME-classify, hash, and de-duplicate
4. **Export** — Convert each `.org` file to HTML with kind-based renderers
5. **Generate Index** — Create `index.html` with all pages
6. **Generate Graph** — Create `graph.html` with D3 visualization
7. **Generate Relationships** — Create `related.html` and its versioned local data
8. **Generate Timeline** — Create `timeline.html` and its versioned local runtime
9. **Publish Assets** — Write `assets/`, `assets.json`, CSS, JS, fonts, and icons

### Test and Export Commands

From the canonical checkout, run the complete ERT suite with Emacs 30.2:

```powershell
& "C:\path\to\emacs-30.2\bin\emacs.exe" -Q --batch `
  -L . -L test -l test/org-museum-test.el -f ert-run-tests-batch-and-exit
```

For the configured real wiki, run `M-x org-museum-export-all`. This rebuilds
the recoverable index and HTML under `dist/`; it does not modify the
source Org pages or the Org-roam database.

## Troubleshooting

### Pages Not Linking Correctly

Ensure your links use the correct syntax:

```org
[[file:target.org][Description]]
```

Not:

```org
[[target.org][Description]]  ;; This won't work
```

### Graph Missing Nodes

- Run `org-museum-export-all` to regenerate the index
- Check that your `.org` files have valid `#+TITLE:` or `#+ROAM_TITLE:` properties

### CSS Not Loading

Verify that `org-museum-css-file` points to a valid path relative to the plugin directory.

## Version History

### 2026-10-12 — Reading and graph consistency

- Preserves image `ATTR_HTML` sizing and alignment; non-media attachments remain inline links in article text.
- Shares distinct Org heading colours across reading, Org Mode, and related reading, including deeply nested list-based headings and both themes.
- Aligns article metadata with its table-of-contents control and keeps metadata spacing independent of body typography.
- Repairs nested attachment resolution, related-reading navigation and copying, sidebar empty-search feedback, and narrow navigation.
- Improves graph layouts, label collision handling, reciprocal edge routing, and graph interaction; retains real graph data.
- Preserves Org table text and configures background export pipes for UTF-8 on Windows.
- Bundles Maple Mono NF CN Regular with its SIL OFL license and SHA-256 record.
- Preserves existing published image assets when GitHub Actions rebuilds source notes.

### v2.4.2

- Bundles the complete Highlight.js 11.10.0 browser language set for offline code highlighting
- Normalizes punctuation-bearing language aliases such as C++, C#, F#, and X++
- Deduplicates reciprocal page references into one graph connection
- Opens graph articles with one click while preserving keyboard navigation and theme state
- Makes page creation and rename failures transactional and keeps theme controls semantically consistent
- Adds guarded two-stage GitHub Pages publishing with managed-file and privacy checks

### v2.4.1

- Keeps narrow article navigation and theme controls reachable down to 320 px
- Reports mobile drawer and table-of-contents state with matching accessible labels
- Preserves a manually loaded workspace as the authoritative runtime and resource root
- Avoids full Org syntax-tree work in routine health checks while retaining export-aware fallbacks
- Establishes the fetched and verified remote tag as the stable baseline

### v2.4.0

- Reloads stale loaded implementations before any export writes
- Uses stable section anchors and Chinese-by-default HTML language metadata
- Prioritizes filtered mobile search results and enlarges navigation targets
- Externalizes shared browser runtimes with content hashes and offline-only assets
- Normalizes source files to LF and compiles without warnings on current Org

### v2.3.0

- Fix-13: Pre-declare `org-museum--dispatch-transient` to prevent void-variable errors
- Fix-14: New `org-museum-pages-subdir` for consistent page organization
- Fix-15: Added `org-museum--pages-base-dir` helper
- Fix-16: Page creation now correctly follows the normalized category directory structure

### v2.2.0

12 targeted fixes including:
- Bidirectional linked-from stale removal
- Debounced on-save processing
- D3 simulation pre-heat for large graphs
- Local graph neighbour capping with overflow node

### v2.1.0

- Zen mode and scroll spy
- Tube reading progress indicator
- Graph edge arrow rendering

### v2.0.0

- MECE refactoring
- Improved D3 graph with SVG markers
- Monokai theme refinements

## License

Copyright (C) 2026. Distributed under GPL v3.
