"""把机器索引导出成人可读的章节目录与 CSV。"""

from __future__ import annotations

import csv

from .textio import INDEX_DIR, INDEX_EXPORT_DIR, read_json, write_json


def export() -> None:
    index = read_json(INDEX_DIR / "index.json")
    INDEX_EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    chapters = index["chapters"]
    volumes = index["volumes"]

    # CSV：给表格软件/脚本用
    with (INDEX_EXPORT_DIR / "章节索引.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["seq", "src_num", "volume", "title", "chars", "flags"])
        for chapter in chapters:
            writer.writerow(
                [
                    chapter["seq"],
                    chapter["src_num"],
                    chapter["volume"],
                    chapter["title"],
                    chapter["chars"],
                    "|".join(chapter.get("flags", [])),
                ]
            )

    # JSON：给工具用，和 data/30_index/index.json 同源
    write_json(INDEX_EXPORT_DIR / "章节索引.json", index)

    # Markdown：按分卷分组的目录
    lines = [
        "# 章节目录",
        "",
        f"- 章节数：{len(chapters)}",
        f"- 总字数：{index['stats']['chars']:,}",
        "- 机器索引：`data/30_index/index.json`",
        "- 表格索引：`原著/索引/章节索引.csv`",
        "",
    ]
    by_seq = {chapter["seq"]: chapter for chapter in chapters}
    for volume in volumes:
        title = volume["volume"]
        start, end = volume["start_seq"], volume["end_seq"]
        lines.append(f"## {title}（第{start}–{end}章，{volume['chapters']}章）")
        lines.append("")
        lines.append("| 章 | 源编号 | 标题 | 字数 | 标记 |")
        lines.append("|---|---|---|---|---|")
        for seq in range(start, end + 1):
            chapter = by_seq.get(seq)
            if not chapter:
                continue
            flags = "、".join(chapter.get("flags", []))
            lines.append(
                f"| {seq} | {chapter['src_num']} | {chapter['title'] or '（无题）'} | "
                f"{chapter['chars']} | {flags} |"
            )
        lines.append("")
    (INDEX_EXPORT_DIR / "章节目录.md").write_text("\n".join(lines), encoding="utf-8")

    # 分卷索引：边界、章数、字数
    volume_lines = [
        "# 分卷索引",
        "",
        "> 分卷边界按起点官方目录对齐（`data/00_official/volumes.json`），共 11 卷。",
        "",
        "| 分卷 | 起止章 | 章数 | 字数 |",
        "|---|---|---|---|",
    ]
    for volume in volumes:
        chars = sum(
            by_seq[seq]["chars"] for seq in range(volume["start_seq"], volume["end_seq"] + 1) if seq in by_seq
        )
        volume_lines.append(
            f"| {volume['volume']} | {volume['start_seq']}–{volume['end_seq']} | "
            f"{volume['chapters']} | {chars:,} |"
        )
    (INDEX_EXPORT_DIR / "分卷索引.md").write_text("\n".join(volume_lines) + "\n", encoding="utf-8")

    (INDEX_EXPORT_DIR / "README.md").write_text(
        """# 原著索引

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
""",
        encoding="utf-8",
    )
    print(f"索引已导出: {INDEX_EXPORT_DIR}")
