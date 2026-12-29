# Chat knowledge pipeline

`museum_pipeline.py` is the shared entry for source validation, local preview,
Actions export and reviewed source publication. Python 3.10+ and Emacs
27.1+ are required. SQL exports also use Node.js 22+ to batch-format literal code blocks using the bundled DuckDB dialect. No npm install or query execution is needed for export. The publisher checkout is pinned to a commit in the source
repository's workflow. Notes are data: batch export disables Babel evaluation.

```sh
python tools/museum_pipeline.py validate --root /path/to/org-notes
python tools/museum_pipeline.py build --root /path/to/org-notes --engine . --output /path/to/new-preview
python tools/museum_pipeline.py check --root /path/to/org-notes --file notes/knowledge/topic/note-12345678.org
python tools/museum_pipeline.py review --root /path/to/org-notes
```

Build requires an absent output directory and preserves legacy HTML bytes.
Only pages/resources/assets and selected public site files enter its artifact;
source notes, credentials, configuration and private skills do not. New pages
live under `pages/collected/<kind>/<topic>/<stable-id>.html`. The generated
`museum-release.json` records source commit, note paths and content hashes;
each new page contains matching source-commit and note-hash metadata. A deploy
success alone is insufficient to claim that a specific note is visible.
The `verify --commit <source-sha>` command fetches the live receipt and pages,
checks those metadata values, and prints MUSEUM-PUBLISHED-RECEIPT only after
actual HTTP verification. Actions deploy logs expose this attestation to Chat
when its web tools cannot access Pages directly; failures never print success.

Source notes live in `notes/{programming,knowledge,reading,ideas}/<topic>/<id>.org`.
Required headers: TITLE, WIKI_ID (same as filename), CATEGORY, FILETAGS, DATE
(ISO date), SOURCE and INGEST_ID. Missing sources are stated explicitly. Never
put private material in a public draft. Raw active HTML and external export
directives are rejected. Code samples are retained and are not executed.

The private personal plugin in Org-Skills owns Chat routing and GitHub receipts.
It pins the two existing content skills; those skills are not in this public
repository. Chat must have GitHub read and write tools. This batch entry cannot
make unavailable Chat tools appear or replace real Chat acceptance testing.

Optional Emacs setup (after loading org-museum):

```elisp
(require 'org-museum-source-sync)
(setq org-museum-source-sync-root "/path/to/org-notes/"
      org-museum-source-sync-python "python")
(org-museum-source-sync-mode 1)
```

Saving a managed file queues local checks of changed files only. The default
delay is two seconds. Enabling the mode never starts a push. Global ID and
wiki-link checks run against the publication snapshot.

1. Run `M-x org-museum-source-sync-now` from an edited note to review saved
   changes. Only the current changed note is preselected. Attachments and
   deletions require explicit selection. A draft pushed to a public Git
   repository is public even when omitted from the site.
2. Use `SPC` to toggle a file and `RET` to see the saved diff or attachment
   digest. Use `g` to refresh and clear selections, or `q` to leave.
3. Use `C-c C-c` to confirm once. The process verifies HEAD, the saved
   digests, branch, remote and empty index, validates the selected snapshot
   in a detached worktree, then pushes without force. A stale selection or
   newer remote requires another review. Failures never schedule a push.
   GitHub Actions verifies deployment separately.

The CLI accepts `sync --selection -` with a reviewed JSON object on stdin.
Keep the `base` and only approved entries in `files` from the local review,
including `path` and `digest`. The review contains private draft diffs.
Keep it outside the repository. Calling CLI sync without a selection fails.

### Compact V2 decision declarations

The author still chooses the correct option via a zero-based `answer` and
supplies evidence for each scenario. The publisher derives omitted
`expected` labels from the options and inherits an omitted
`counter.condition` from the first case. Supply different conditions
explicitly. Supplied labels must match. Keep independent expected labels
where an option reorder must be caught. Numeric and SQL expectations
remain mandatory. Existing declarations need no migration. Enable compact
authoring only after the published workflow pins this parser.
To create a compact draft, run
`python skills/interactive-knowledge-engineering/lessons.py draft lesson.json --paired --compact`.
No existing file is rewritten.

Loading the adapter blocks legacy HTML deployment to an Actions-owned target.
Existing org-roam/pages remains an independent source workspace. Do not use
its legacy HTML push to publish the new notes/ repository.

Validation:

```sh
python -m unittest discover -s test -p 'test_museum_pipeline*.py' -v
MUSEUM_TEST_LEGACY=/path/to/org-notes MUSEUM_TEST_EMACS=emacs python -m unittest discover -s test -p test_museum_pipeline_build.py -v
```

Git integration tests use actual temporary bare repositories, including
concurrent/disjoint writes, same-file conflict, repeated sync, offline recovery
and preservation of staged changes. A real pre-push hook advances the remote
after negotiation to verify that a rejected update preserves source changes
and succeeds after refetching. Local HTTP tests reject stale releases, missing
pages and mismatched content hashes instead of returning a published receipt.
These deterministic and Git/HTTP integration checks currently total 19 tests.
The optional real-site export regression
checks Chinese titles, attachments, legacy bytes and a Babel execution probe.

## Updating a published URL

Each newly built page now exposes its exact Git source through a `text/org`
alternate link, `museum-wiki-id` and `museum-source-path`. The release manifest
also includes the pinned raw source URL. Query strings and fragments describe
presentation state and never select a different note.

`museum_update.py resolve --root /path/to/org-notes --url <page> --output context.json`
checks the real page, release version and original tracked Org file, and returns
`operation: update`, its stable identity/path, the full Git source, and the
filtered published Org body separately. Run the existing private note-reforge
skill on the full source and save its candidate outside the source repository.
Neither existing content skill needs to change.

`museum_update.py update --root /path/to/org-notes --context context.json --candidate candidate.org --output submitted.json --wait 300`
preserves metadata spelling, references, anchors, existing heading names and
literal code, checks the latest target blob, and commits only the existing file.
Unrelated remote changes can be rebased safely; a same-file change stops the
update. A repeat with unchanged content reuses the source revision.

`museum_update.py status --root /path/to/org-notes --context submitted.json`
reports commit, Actions and verified Pages status separately. Success requires
the deployed HTTP attestation to match this note's ID, path and committed hash.
Declared Museum-Update commits can be checked in CI with `check-commit --base
<parent> --commit <head>`; creating a file or changing identity is rejected.

Clients without a working Pages TLS route can use `resolve --cloud` to execute
the same resolver in the read-only resolve-url.yml workflow. Chat clients can
read its `MUSEUM-URL-RESOLVED` evidence through connected GitHub tools. The normal
publish workflow also records these bindings after real HTTP verification.
Historical HTML with no verified Git source binding stops without creating or
renaming a note. Its filtered Org body is not a complete editable source.

The URL workflow adds 16 tests covering identity, historical metadata, missing
sources, literal code, references, stale pages, in-place/idempotent updates and
real same-file Git conflicts. A live regression updated python-sum-function at
its original path and verified the deployed note hash against the source blob.
Existing note-reforge and programming skill files were not modified.
Resolution failures emit MUSEUM-URL-FAILED with their exact stage and cause;
missing bindings and network failures never cause a replacement note to be made.

### Emacs 控制正文表格实验

手写声明时，在表格正上方的空行输入 `#+mu` 按 Tab，再输入 `av` 按 Tab，即可得到 `#+MUSEUM_INTERACTIVE: average`。不记得组件名称时，在冒号后的空格处按 Tab 从六种实验中选择。使用 Evil 时在插入模式操作。

- 多列表可输入列名前缀按 Tab，或直接按 Tab 选列。候选来自下一行的唯一文字表头，具体数据在复算时校验。
- 输入 `con` 按 Tab 补全 `condition`，再按 Tab 输入阈值，回车接受默认值 60。也可以直接手写 `condition 60 成绩`。
- 在行尾输入冒号或空格可查看提示。补全只在声明行末生效，保留普通表格的 Tab 换列功能。

在 Org 空行运行 `M-x org-museum-interactive`，从六种实验里选择并插入例表。在已有表格的数值列运行即可添加声明。分组或关联使用整张两列表，关联从左表启用。

在声明行或表格内再次运行同一命令，可预览、复算、切换组件或移除实验。多列表可更换计算列，条件判断可修改阈值。切换只改声明，移除保留原表，JOIN 的右表也能打开菜单。

`M-x org-museum-interactive-preview` 直接预览当前实验，包含未保存的表格修改。使用 `org-museum-source-sync-python` 指定的 Python，默认 python。预览仅在本机 127.0.0.1 提供，10 分钟后或下一次成功启动预览时停止旧服务。浏览器里的操作不会写回 Org，修改源表后请重新预览。

在声明行按 `C-c C-c` 查看计算结果。此操作不保存、不联网、不执行源代码。

    #+MUSEUM_INTERACTIVE: average
    | 余额 |
    |------|
    |  100 |
    |  200 |
    | NULL |

支持 `average`、`summary`、`rank`。原有 `M-x org-museum-average` 仍可直接插入平均值实验。多列时在关键字后写唯一列名，例如 `#+MUSEUM_INTERACTIVE: average 余额`。
声明紧贴表格。第一行为文字表头，正文 2–16 行，指定列允许 ±1000000 内整数或 NULL。
NULL 不计入分母，0 计入。原有 MUSEUM_LAB 声明保持兼容。公开发布前确保 Actions 已固定到支持该关键字的引擎版本。

列统计显示非空行数、合计、最小值和最大值。全空列只有计数为 0，其余显示 NULL。
排名按原行顺序展示序号、排名和密集排名，默认降序。并列时仅序号按原行号区分，NULL 不参与排名。网页可切换升降序，Emacs 复算使用默认降序。

在同一个命令里还可选择以下三种实验。声明放在第一张表的正上方，数据为 1–16 行。

| 声明 | 输入 | 操作 |
| --- | --- | --- |
| #+MUSEUM_INTERACTIVE: group | 第一列为分组键，第二列为数值 | 修改键，观察各组非空数、合计和均值 |
| #+MUSEUM_INTERACTIVE: join | 左表为键和数值，空一行，右表为键和标签 | 在左表启用。默认 LEFT JOIN，网页可改为 INNER JOIN |
| #+MUSEUM_INTERACTIVE: condition 60 | 单列数值，多列时在阈值后写列名 | 默认大于等于 60，网页可修改阈值或切换为严格大于 |

键按文本比较。NULL 在分组时汇为一组，连接时不相互匹配，条件判断时产生未知值。所有计算只读取表格字面值，不执行源代码。修改网页输入不写回笔记。
