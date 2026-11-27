# AGENTS.md

本文件给所有进入仓库的 Agent（Cursor、DSH、其他）看。项目总则见
`.cursor/rules/00-project.mdc`，人读说明见 `README.md`。

## 这是什么

《凡人修仙传》的整理与衍生创作工程：

1. 原著校勘（错别字、广告、乱码、章序）
2. B 站动画版小说化
3. 人物主线
4. 人物列传与多视角番外

## 先读

1. `README.md` — 项目结构与当前状态
2. `docs/报告/校勘审计.md` — 语料问题清单
3. `corrections/rules/proofread_guide.md` — 校勘判据
4. `.cursor/rules/` — 总则、校勘、文风、人物四份规则

## 命令

```bash
python3 tools/mj.py status
python3 tools/mj.py build
python3 tools/mj.py audit
python3 tools/mj.py characters
python3 tools/mj.py bio
python3 tools/mj.py index
python3 tools/mj.py fix --dry-run
python3 tools/mj.py fix
python3 tools/mj.py merge
python3 tools/mj.py official
python3 tools/mj.py batch new --size 6 --start 1 --end 60
python3 tools/mj.py batch apply corrections/batches/out/batch-0001.json
python3 tools/mj.py chapter 128
python3 tools/mj.py search 掌天瓶
python3 tools/mj.py timeline 韩立
python3 tools/anim.py new --episode 1 --title "集标题"
python3 tools/anim.py ingest B站小说/第001集/素材/ep001.srt --episode 1
python3 tools/anim.py outline --episode 1
python3 tools/anim.py brief 1 --write
```

## 数据纪律

- `原著/原文/` 是底本，已含提交过的校勘；只能经 `mj merge` / `mj batch apply` 改写，不手改。
- `原著/章节/`、`原著/索引/` 由 `mj build` 从原文生成，不手改。
- `data/20_canon/` 只由 `mj build` 生成，不手改。
- `data/40_proofread/` 是待提交校勘稿，只由 `mj fix` / `mj batch apply` 写入，`mj merge` 提交回原文。
- 校勘必须留规则或批次日志，禁止一次性脚本悄悄改正文。
- 人物内容放 `列传/<人界篇|灵界篇>/<人物>/`（人物志、素材、小说）；动画内容放 `B站小说/第XXX集/`。

## 写作纪律

- 章号用底本 `seq`，不是源文件里错乱的编号。
- 人物、地名、功法、时间线必须有检索依据；没有就写"待考"。
- 不改剧情、结局、关系、战力。
- 不现代化、不用网络梗、不写系统流。
- 校勘不是润色；能不动就不动。

## 当前状态

- 底本 2439 章，714 万字；已按官方目录补缺、去重、重排。
- 机械校勘 2308 处（413 章）已合并进原文。
- 语义校勘未全量开始；第 1 章 AI 样板已合并。
- 起点官方目录已比对并迁移：原始条目 2,451，去空标题/重号后 2,437；缺 8 章已补，5 组重复版本已删。旧→新 seq 见 `data/30_index/migration.json`。
- 分卷已按起点 11 卷对齐：卷首定义在 `data/00_official/volumes.json`，全本无“未标注分卷”；人界/灵界篇界随第八卷卷首移到第 1264 章。
- 动画小说化目录与工具就绪，缺字幕素材。
- 人物主线有韩立骨架；列传按人界篇 / 灵界篇分两目录，已建 141 人目录、何仙师人物志与 1 篇试写。

## 验证

```bash
python3 -m unittest discover -s tools/tests -v
python3 tools/mj.py audit
```
