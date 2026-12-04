# 凡人工坊 · MortalsJourney

围绕忘语《凡人修仙传》原著的长期整理与衍生创作工程：

1. **原著校勘**：修错别字、去广告、补漏字、理章序。
2. **动画小说化**：把 B 站动画版沉淀为新的小说文本。
3. **人物主线**：梳理主要人物的成长线、关系线与关键选择。
4. **人物列传**：为人物立传，拓展多视角成长线，必要时写成新小说。

工程以 Cursor 为主要工作台，提供项目级 rules、skills 与一套可复跑的 Python harness。
所有产出都可追溯到 `原著/章节` 的章号；不允许凭记忆补设定。

## 当前进度

| 工作流 | 状态 | 产出 |
|---|---|---|
| 原著校勘 | 机械层 + 官方目录对齐；语义层待全量 | `原著/原文/`（2,439 章）、`data/40_proofread/`（待提交校勘稿） |
| 结构整理 | 官方目录对齐 | 2,439 章，714.3 万字，广告/乱码/重复已清 |
| 人物主线 | 方法 + 韩立骨架 | `docs/03-人物主线.md` |
| 人物列传 | 人界篇 / 灵界篇两目录，147 人目录（人界篇 82 篇人物志已成稿，灵界篇待补）+ 1 篇试写 | `列传/` |
| 动画小说化 | 工具与目录就绪，缺素材 | `B站小说/`；等待 B 站字幕/台本 |

- 底本审计：`docs/报告/校勘审计.md`
- 官方目录比对：`docs/报告/官方目录比对.md`、`原著/索引/缺章清单.md`
- 第 1 章样板：`docs/报告/第1章校勘样板.md`
- 人物索引：`列传/人物索引.md`
- 待考人物体检：`docs/报告/待考人物分析.md`（旧表 40 行里 24 行不是人名），非人名清单 `docs/glossary/non_person_terms.json`

## 仓库索引

点击目录名可进入该目录查看内部文件；正文中内联的链接直接打开对应文件（说明、索引、报告等）。

### 一级目录

| 目录 | 作用 |
|---|---|
| [`原著/`](原著) | 底本与分章成品，校勘的唯一事实来源 |
| [`列传/`](列传) | 人物目录、人物志、素材与新小说 |
| [`B站小说/`](B站小说) | 动画小说化：分集目录、模板、参考材料 |
| [`data/`](data) | 机器底本、索引与校勘工作稿（由 `mj build` / `mj fix` 生成） |
| [`corrections/`](corrections) | 校勘规则、AI 批次、diff 日志、被移出正文的内容 |
| [`tools/`](tools) | Python harness、字幕工具与测试 |
| [`docs/`](docs) | 方法文档、术语表、审计与比对报告 |
| [`.cursor/`](.cursor) | 项目级 rules 与 skills |

根目录另有 [`AGENTS.md`](AGENTS.md)（Agent 入口）与 [`README.md`](README.md)（本文件）。

### 二级目录

**`原著/`** — [说明](原著/README.md)

- [`原文/`](原著/原文)：底本 txt（UTF-8，校勘已合并）；`备份/` 存历次 merge 快照
- [`章节/`](原著/章节)：按章拆分的 Markdown，共 2,439 章（`0001.md` 起）
- [`索引/`](原著/索引)：[章节目录](原著/索引/章节目录.md)、[分卷索引](原著/索引/分卷索引.md)、[缺章清单](原著/索引/缺章清单.md)、`章节索引.csv` / `.json`

**`列传/`** — [说明](列传/README.md) · [人物索引](列传/人物索引.md)

- [`人界篇/`](列传/人界篇)：82 个人物目录（`人物志.md` + `素材/` + `小说/`），篇内人物表见 [README](列传/人界篇/README.md)
- [`灵界篇/`](列传/灵界篇)：65 个人物目录，篇内人物表与节点见 [README](列传/灵界篇/README.md)

单个人物目录的结构以 [`列传/人界篇/韩立/`](列传/人界篇/韩立) 为范本：`人物志.md`、`素材/`（时间线、摘录、设定、检索记录）、`小说/`。

**`B站小说/`** — [说明](B站小说/README.md)

- [`模板/`](B站小说/模板)：`素材/`、`成稿/` 空架，用于新建分集
- [`参考/`](B站小说/参考)：[分集目录](B站小说/参考/分集目录.md)、百度百科词条摘录
- [`第001集/`](B站小说/第001集)：占位分集，含 `素材/`、`成稿/`、`工作单.md`、`meta.json`

**`data/`** — [说明](data/00_official/README.md)

- [`00_official/`](data/00_official)：起点官方章节目录快照（只存目录与试读，不存 VIP 正文）、`volumes.json`、`gaps/`
- `00_raw/`：原始抓取暂存（当前为空，未纳入版本库，故不加链接）
- [`10_normalized/`](data/10_normalized)：编码归一化后的逐行文本 `novel.txt`
- [`20_canon/`](data/20_canon)：机器底本 `novel.txt`、`novel.jsonl`
- [`30_index/`](data/30_index)：`index.json`、`audit.json`、`characters.json`、`migration.json`
- [`40_proofread/`](data/40_proofread)：校勘工作稿 `chapters/`、`changes.jsonl`、`state.json`

**`corrections/`**

- [`rules/`](corrections/rules)：[校勘判据](corrections/rules/proofread_guide.md)、`safe_fixes.json`、`typos.json`
- [`batches/`](corrections/batches)：AI 校勘批次，`in/` 待校、`out/` 已校
- [`logs/`](corrections/logs)：批次与 merge 的 diff 日志
- [`notes/`](corrections/notes)：被移出的作者感言与广告

**`tools/`**

- [`mj.py`](tools/mj.py)：主 harness（build / audit / fix / merge / batch）
- [`anim.py`](tools/anim.py)：字幕导入、切场、工作单
- [`mjlib/`](tools/mjlib)：分章、清洗、审计、人物、校勘、批次实现
- [`tests/`](tools/tests)：单元测试

**`docs/`**

- `01-原著校勘.md` … `04-人物列传.md`、[`ROADMAP.md`](docs/ROADMAP.md)：四条工作流的方法与规划
- [`glossary/`](docs/glossary)：`characters.json`（人物词表）、`non_person_terms.json`、[术语](docs/glossary/术语.md)
- [`报告/`](docs/报告)：[校勘审计](docs/报告/校勘审计.md)、[官方目录比对](docs/报告/官方目录比对.md)、[第1章校勘样板](docs/报告/第1章校勘样板.md)、[待考人物分析](docs/报告/待考人物分析.md)

**`.cursor/`**

- [`rules/`](.cursor/rules)：总则、校勘、文风、人物四份规则（`00-project` / `10-canon` / `20-prose` / `30-character`）
- [`skills/`](.cursor/skills)：`novel-proofread`、`animation-novelize`、`character-codex`

## 快速开始

```bash
python3 tools/mj.py status              # 看底本状态
python3 tools/mj.py build               # 原始 txt -> 原著/章节 + 索引
python3 tools/mj.py index               # 只重导原著索引
python3 tools/mj.py audit               # 重新生成审计报告
python3 tools/mj.py characters          # 重建人物索引（列传/人物索引.md）
python3 tools/mj.py bio                 # 按两篇生成/补齐人物目录
python3 tools/mj.py fix                 # 机械校勘 -> data/40_proofread
python3 tools/mj.py merge               # 校勘稿改动回写原文，并重建章节/索引/底本
python3 tools/mj.py official            # 比对起点官方目录，生成缺章清单
python3 tools/mj.py chapter 1           # 看某一章
python3 tools/mj.py search 掌天瓶        # 全文检索
python3 tools/mj.py timeline 韩立        # 人物出场时间线
```

> `build` 会重建 `原著/章节` 与索引，`fix` 会覆盖 `data/40_proofread`。
> `merge` 才是把校勘稿写进 `原著/原文` 的提交动作；`batch apply` 成功后会自动执行。
> 原文已含已提交的校勘，重跑 `build`/`fix` 不会丢这部分成果。

## 校勘流水线

```
原著/原文（UTF-8）
  └─ ingest   编码归一化（兼容 GB18030 旧稿）
      └─ build  分章 + 去广告 + 去乱码 + 整章去重 + 顺序重编号
          ├─ 原著/章节/ + 原著/索引/
          └─ audit  统计、结构异常、疑似错字
              └─ fix     高置信词表替换（错字、异体字、半角标点）
                  └─ batch  逐批 AI 校勘（漏字、错词、错乱段落、引号）
                      └─ merge  改动回写 原著/原文，再重建章节、索引与底本
```

分章后的章号是**顺序号 seq**，不是源文件里错乱的章号。
迁移后每章的 `src_num` 等于新 `seq`；旧号与新号映射见 `data/30_index/migration.json`。

## 语料审计要点

- 底本 21.1 MB（UTF-8），7,782,843 字符，303,971 行（官方重排后；原 GB18030 版、历次 merge 快照在 `原著/原文/备份/`）。
- 可读底本 2,439 章、7,142,500 字，平均 2,928 字/章。
- 已知结构问题（迁移前）：源编号缺失 57 个、同号不同文 42 组、整章重复 22 处、
  近似重复 33 处；迁移时已按官方目录重排，旧号见 `data/30_index/migration.json`。
- 官方目录（起点 107580）已存 `data/00_official/`：原始正文条目 2,451，去掉空标题/重号条目后 2,437；
  底本 2,439 章。2026-11-27 已补 8 个缺章、删 5 组重复版本、按官方顺序重排。
  详见 `docs/报告/官方目录比对.md`；旧→新 seq 映射在 `data/30_index/migration.json`。
- 分卷已按起点官方 11 卷对齐：第 1–4 卷补齐卷名，第 5–9 卷的错位卷界已修正，
  全本 2,439 章无“未标注分卷”。卷首定义在 `data/00_official/volumes.json`。
- 广告水印不仅成段，还大量插在句中；机械层残留已清零，语义层仍需逐批复核。
- 机械层 2,308 处修订已合并进原文；`data/40_proofread/` 只剩待提交的语义改动。
- 插入型乱码字已识别并清除：龘、垩、冇、圞、灬、吖、丅、丄、亐、囧、…
  共约 1,500 字。

## 动画小说化

```bash
python3 tools/anim.py new --episode 1 --title "集标题"
python3 tools/anim.py ingest B站小说/第001集/素材/ep001.srt --episode 1
python3 tools/anim.py outline --episode 1
python3 tools/anim.py brief 1 --write
python3 tools/anim.py status
```

支持 `.srt`、`.ass`、B 站字幕 JSON。当前**没有动画字幕素材**，第 001 集为占位目录。
拿到字幕/台本后，按 `.cursor/skills/animation-novelize` 的流程执行。

## 人物

- 词表：`docs/glossary/characters.json`（141 人，含别名、`arc`、`cross`）。
- 索引：`列传/人物索引.md`（按人界篇 / 灵界篇分组，含次数、首末登场、同场人物）。
- 目录：`列传/人界篇/<人物>/`、`列传/灵界篇/<人物>/`（人物志 + 素材 + 小说）。
- 篇目：`arc` 填 `人界` 或 `灵界`；跨篇人物加 `cross: true`，目录只放主篇一处。
- 主线：`docs/03-人物主线.md`（方法 + 韩立骨架）。
- 列传：`docs/04-人物列传.md`（体例 + 首批五篇 + 多视角提案）。
- 试写：`列传/人界篇/韩立/小说/韩立传·少年篇.md`。
- 样例：`列传/人界篇/何仙师/人物志.md`（红尘劫，第 412 章）。

新增人物：先改词表（补 `arc`），再 `mj characters && mj bio --name <人物>`。

## 版权与使用

本项目用于个人整理、校勘研究与同人创作。`原著/原文`、`原著/章节` 与全量正文
不用于再分发；对外发布衍生作品时，请只发布原创部分，并注明原著作者忘语。
