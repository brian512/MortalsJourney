# 原著索引

| 文件 | 用途 |
|---|---|
| `章节目录.md` | 按分卷分组的阅读目录，含源编号、标题、字数、标记 |
| `章节索引.csv` | 表格软件/脚本用，UTF-8 BOM，Excel 可直接打开 |
| `章节索引.json` | 完整机器索引，和 `data/30_index/index.json` 同源 |
| `分卷索引.md` | 分卷边界、章数、字数 |

章号说明：

- **seq**：整理后的顺序号，工具与文档统一使用这个编号。
- **src_num**：原始文件里的章号，只用于回溯，存在错乱与重复。
- **flags**：结构标记，如“短章”“源编号冲突”“近似重复正文”。

查找示例：

```bash
python3 tools/mj.py chapter 128
python3 tools/mj.py search 掌天瓶
python3 tools/mj.py timeline 韩立
```
