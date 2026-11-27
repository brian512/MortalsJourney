# 原著

《凡人修仙传》原文与整理成果。

```
原著/
  原文/         底本 txt（UTF-8，已合并校勘）
    备份/       每次 merge 前的原文快照（含 GB18030 原样件）
  章节/         按章拆分的 Markdown，共 2,439 章
  索引/         目录、CSV、JSON、分卷索引、缺章清单
```

- 章号用 **seq**（整理后的顺序号），不是源文件里错乱的章号。
- 2026-11-27 官方重排后，`src_num` 等于新 `seq`；旧号见 `data/30_index/migration.json`。
- 分卷按起点官方 11 卷对齐，卷首定义在 `data/00_official/volumes.json`；逐卷边界见 `索引/分卷索引.md`。
- 章节文件由 `python3 tools/mj.py build` 生成，不要手改。
- 校勘先写 `data/40_proofread/`，再由 `python3 tools/mj.py merge` 回写原文后重建。

查找：

```bash
python3 tools/mj.py chapter 128
python3 tools/mj.py search 掌天瓶
python3 tools/mj.py timeline 韩立
```
