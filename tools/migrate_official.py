#!/usr/bin/env python3
"""一次性迁移：按起点官方目录补缺章、删重复版本、重排章序。

只处理已确认的差异：
- 删除 5 组相邻重复版本；
- 把 5 个放错位置的章节移回官方顺序；
- 插入 8 个缺章（正文来自 data/00_official/gaps/）；
- 拆开 2 个被合并的章节。

迁移后按 1..N 重新编号，并写 data/30_index/migration.json 记录新旧 seq 对应，
供人物索引、列传与文档重新对锚。旧原文备份在 原著/原文/备份/。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mjlib import index_export  # noqa: E402
from mjlib.build import build_chapters, normalize_raw, write_corpus  # noqa: E402
from mjlib.numerals import int_to_cn  # noqa: E402
from mjlib.textio import CANON_DIR, INDEX_DIR, NORMALIZED_DIR, RAW_DIR  # noqa: E402

DROP_DUPLICATES = {877, 1068, 1990, 1999, 2066}
MOVED = {265, 266, 267, 268, 269}
GAP_DIR = Path("data/00_official/gaps")


def load_canon() -> list[dict]:
    with (CANON_DIR / "novel.jsonl").open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_gaps() -> dict[int, dict]:
    gaps = {}
    for path in sorted(GAP_DIR.glob("*.txt")):
        num = int(path.name.split("-", 1)[0])
        title = path.stem.split("-", 1)[1]
        text = path.read_text(encoding="utf-8")
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        gaps[num] = {"title": title, "paragraphs": paragraphs}
    return gaps


def split_chapter(chapter: dict, heading_index: int, new_title: str):
    paragraphs = chapter["paragraphs"]
    left = {**chapter, "paragraphs": paragraphs[:heading_index], "source": "split-left"}
    right = {
        "seq": None,
        "old_seq": None,
        "src_num": None,
        "volume": chapter["volume"],
        "title": new_title,
        "paragraphs": paragraphs[heading_index + 1 :],
        "source": "split-right",
    }
    return left, right


def insert_after(items: list[dict], anchor, new_items: list[dict]) -> list[dict]:
    result = []
    done = False
    for item in items:
        result.append(item)
        if item is anchor:
            result.extend(new_items)
            done = True
    if not done:
        raise SystemExit(f"找不到插入锚点: {anchor.get('title')}")
    return result


def build_target(canon: list[dict], gaps: dict[int, dict]) -> list[dict]:
    by_seq = {chapter["seq"]: chapter for chapter in canon}
    movable = {seq: by_seq[seq] for seq in MOVED}
    base = [chapter for chapter in canon if chapter["seq"] not in DROP_DUPLICATES | MOVED]
    anchors = {chapter["seq"]: chapter for chapter in base}

    def gap_chapter(num: int, volume: str) -> dict:
        return {
            "seq": None,
            "old_seq": None,
            "src_num": None,
            "volume": volume,
            "title": gaps[num]["title"],
            "paragraphs": gaps[num]["paragraphs"],
            "source": "gap",
        }

    base = insert_after(base, anchors[258], [movable[265], movable[266]])
    base = insert_after(base, anchors[259], [movable[267]])
    base = insert_after(base, anchors[260], [movable[268], movable[269]])
    base = insert_after(base, anchors[584], [gap_chapter(582, anchors[584]["volume"])])
    base = insert_after(base, anchors[1230], [gap_chapter(1229, anchors[1230]["volume"])])
    base = insert_after(
        base,
        anchors[1621],
        [
            gap_chapter(1618, anchors[1621]["volume"]),
            gap_chapter(1619, anchors[1621]["volume"]),
            gap_chapter(1620, anchors[1621]["volume"]),
        ],
    )
    base = insert_after(base, anchors[2102], [gap_chapter(2110, anchors[2102]["volume"])])
    base = insert_after(base, anchors[2144], [gap_chapter(2153, anchors[2144]["volume"])])
    base = insert_after(base, anchors[2359], [gap_chapter(2370, anchors[2359]["volume"])])

    c3, c4 = split_chapter(by_seq[1981], 59, "合体后期（四）")
    ren, bei = split_chapter(by_seq[2432], 63, "北极元晶")
    target = []
    for chapter in base:
        if chapter["seq"] == 1981:
            target.extend([c3, c4])
        elif chapter["seq"] == 2432:
            target.extend([ren, bei])
        else:
            target.append(chapter)
    for index, chapter in enumerate(target, start=1):
        chapter["new_seq"] = index
        chapter["chars"] = sum(len(p) for p in chapter["paragraphs"])
    return target


def _cn_volume(volume: str) -> str:
    match = re.match(r"^第(\d+)卷\s*(.*)$", volume)
    if not match:
        return volume
    return f"第{int_to_cn(int(match.group(1)))}卷 {match.group(2)}".strip()


def write_raw(target: list[dict], raw_path: Path) -> None:
    lines = []
    last_volume = ""
    for chapter in target:
        volume = chapter.get("volume", "")
        heading = f"第{int_to_cn(chapter['new_seq'])}章 {chapter['title']}"
        if volume and volume != "未标注分卷" and volume != last_volume:
            heading = f"{_cn_volume(volume)} {heading}"
            last_volume = volume
        lines.extend([heading, ""])
        for paragraph in chapter["paragraphs"]:
            lines.extend([paragraph, ""])
    text = "\r\n".join(lines).rstrip("\r\n") + "\r\n"
    raw_path.write_bytes(text.encode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="按官方目录重排底本（一次性迁移）")
    parser.add_argument("--apply", action="store_true", help="真正写入原文并重建")
    args = parser.parse_args()

    canon = load_canon()
    gaps = load_gaps()
    if len(gaps) != 8:
        raise SystemExit(f"缺章文件应为 8 个，当前 {len(gaps)} 个")
    target = build_target(canon, gaps)
    print(f"目标章节数: {len(target)}（原 {len(canon)}）")
    changed = sum(1 for chapter in target if chapter.get("source"))
    print(f"新增/拆分/移动标记: {changed}")

    raw_path = next(RAW_DIR.glob("*.txt"))
    if not args.apply:
        print("dry-run：未写入。加 --apply 执行迁移。")
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = RAW_DIR / "备份" / f"{raw_path.stem}.官方重排前-{stamp}{raw_path.suffix}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(raw_path, backup)

    write_raw(target, raw_path)
    normalize_raw(raw_path)
    chapters, anomalies = build_chapters(NORMALIZED_DIR / "novel.txt")
    if len(chapters) != len(target):
        raise SystemExit(f"重建章节数 {len(chapters)} != 目标 {len(target)}")
    write_corpus(chapters, anomalies, source=str(raw_path))
    index_export.export()

    migration = []
    for chapter in target:
        migration.append(
            {
                "new_seq": chapter["new_seq"],
                "old_seq": chapter.get("old_seq", chapter.get("seq")),
                "title": chapter["title"],
                "chars": chapter["chars"],
                "source": chapter.get("source", "existing"),
            }
        )
    (INDEX_DIR / "migration.json").write_text(
        json.dumps(
            {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "backup": str(backup),
                "old_chapters": len(canon),
                "new_chapters": len(target),
                "chapters": migration,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (Path("corrections/logs") / f"official-migration-{stamp}.json").write_text(
        json.dumps(
            {
                "at": datetime.now().isoformat(timespec="seconds"),
                "backup": str(backup),
                "old_chapters": len(canon),
                "new_chapters": len(target),
                "dropped_duplicates": sorted(DROP_DUPLICATES),
                "moved": sorted(MOVED),
                "gaps": sorted(gaps),
                "splits": [1981, 2432],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"已写入: {raw_path}")
    print(f"备份: {backup}")
    print(f"新章数: {len(chapters)}")
    print(f"迁移表: {INDEX_DIR / 'migration.json'}")


if __name__ == "__main__":
    main()
