---
name: novel-proofread
description: 校勘《凡人修仙传》原著文本，处理错别字、乱码、漏字、标点与广告残留。当用户说"校勘""校对""修错别字""整理原著"或要求处理 data/40_proofread、corrections/batches 时使用。
---

# 原著校勘

## 先决条件

- 底本在 `原著/原文/`，已含提交过的校勘；改动只能经 `mj merge` 回写，不手改。
- 按章文本在 `原著/章节/`，由 `mj build` 从原文生成。
- 判据在 `corrections/rules/proofread_guide.md`，先读一遍。
- 机械规则在 `corrections/rules/safe_fixes.json`。

## 流程

### 1. 确认基线

```bash
python3 tools/mj.py status
python3 tools/mj.py audit
```

审计报告在 `docs/报告/校勘审计.md`。先看"结构异常""残留广告""疑似错字"三节。

### 2. 重建工作稿（仅在底本变化后）

```bash
python3 tools/mj.py build
python3 tools/mj.py fix
```

`fix` 会覆盖 `data/40_proofread/`，逐批 AI 校勘的成果会丢。
如果已经做过 AI 批次，**不要随便重跑 `build`**，先确认。

### 3. 切批

```bash
python3 tools/mj.py batch new --size 6 --start 1 --end 60
```

生成 `corrections/batches/in/batch-XXXX.json`。一次只处理一个批次。

### 4. 校勘

读取批次 JSON，逐章修改 `text` 里的段落，输出到
`corrections/batches/out/batch-XXXX.json`。

- 必须原样带回 `seq` 和 `hash`。
- `paragraphs` 必须覆盖全章。
- 只修错字、漏字、标点、乱码、重复；不改剧情文风。
- 存疑处在 `notes` 里说明，不要硬改。

### 5. 回写与验证

```bash
python3 tools/mj.py batch apply corrections/batches/out/batch-0001.json
```

工具会检查 hash、章节归属、字数变化（<10%）。失败就按报错修输出，不要绕过。
`apply` 成功后会自动 `merge`：把改动写回 `原著/原文`，再重建章节、索引与底本。
若只想先落在校勘稿，用 `batch apply ... --no-merge`，之后再手动 `mj merge`。
回写后抽查：

```bash
python3 tools/mj.py chapter 1
```

### 6. 收尾

- 更新 `data/40_proofread/state.json` 的统计（工具自动），并记录 `merged_to_source`。
- 重大结构问题（缺章、章号错乱）写进 `docs/报告/`，不要在校勘批次里补写正文。

## 判断口诀

1. 乱码/拼音/广告 → 删或还原。
2. 同音/形近 → 用上下文和人物词表确认。
3. 漏字/多字 → 补/删最小必要字。
4. 标点 → 修标点。
5. 读不通又拿不准 → 保留原文，写 notes。

## 禁止

- 不改剧情、设定、胜负、人物关系。
- 不润色、不现代化、不统一"的/地/得"。
- 不改人名地名功法名，除非有硬证据。
- 不补写缺失章节。
- 不直接编辑 `data/20_canon/` 或 `data/40_proofread/novel.jsonl`。
