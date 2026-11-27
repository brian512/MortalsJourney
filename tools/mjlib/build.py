"""把原始语料整理成可读底本：分章、去广告、去乱码、按顺序重编号。"""

from __future__ import annotations

import collections
import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

from .clean import classify_removed
from .headings import parse_headings
from .numerals import int_to_cn
from .volumes import align_volumes
from .textio import (
    CANON_CHAPTER_DIR,
    CANON_DIR,
    INDEX_DIR,
    NORMALIZED_DIR,
    RAW_DIR,
    CORRECTIONS,
    normalize_newlines,
    read_text,
    sha1,
    write_json,
)


@dataclass
class Chapter:
    seq: int
    src_num: int
    volume: str
    title: str
    paragraphs: list[str]
    notes: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    removed_count: int = 0
    src_pos: int = 0
    body_hash: str = ""
    dropped: bool = False

    @property
    def chars(self) -> int:
        return sum(len(p) for p in self.paragraphs)

    @property
    def display_title(self) -> str:
        title = self.title or "（无题）"
        return f"第{int_to_cn(self.seq)}章 {title}"

    def to_index(self) -> dict:
        return {
            "seq": self.seq,
            "src_num": self.src_num,
            "volume": self.volume,
            "title": self.title,
            "chars": self.chars,
            "paragraphs": len(self.paragraphs),
            "flags": self.flags,
            "src_pos": self.src_pos,
        }


def normalize_raw(raw_path: Path) -> tuple[Path, dict]:
    """底本（UTF-8，兼容旧 GB18030）-> UTF-8 逐行文本。"""
    text = normalize_newlines(read_text(raw_path))
    lines = [line.strip() for line in text.split("\n")]
    normalized = "\n".join(lines).strip() + "\n"
    output = NORMALIZED_DIR / "novel.txt"
    NORMALIZED_DIR.mkdir(parents=True, exist_ok=True)
    output.write_text(normalized, encoding="utf-8")
    stats = {
        "raw_bytes": raw_path.stat().st_size,
        "chars": len(normalized),
        "lines": len(lines),
        "non_empty_lines": sum(1 for line in lines if line),
    }
    return output, stats


def _compare_text(chapter: Chapter) -> str:
    return re.sub(r"[^\u4e00-\u9fa5]", "", "".join(chapter.paragraphs))


def _shingles(text: str, size: int = 5) -> set[str]:
    if len(text) <= size:
        return {text}
    return {text[i : i + size] for i in range(len(text) - size + 1)}


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


VOLUME_LINE = re.compile(r"^第?[一二三四五六七八九十]{1,3}卷")
VOLUME_NAME_LINE = re.compile(r"^[\u4e00-\u9fa5]{2,8}$")
TITLE_LINE = re.compile(r"^[^，。！？：；“”（）()]{2,15}$")


def repair_chapter_structure(chapters: list[Chapter]) -> list[Chapter]:
    """修复标题与正文被拆行、广告标题行混入正文等问题。"""
    for chapter in chapters:
        # 去掉正文开头残留的分卷行（"第十卷" / "魔界之战"）
        while chapter.paragraphs and VOLUME_LINE.match(chapter.paragraphs[0]) and len(chapter.paragraphs[0]) <= 20:
            chapter.paragraphs.pop(0)
            if (
                chapter.paragraphs
                and VOLUME_NAME_LINE.match(chapter.paragraphs[0])
                and len(chapter.paragraphs[0]) <= 10
            ):
                chapter.paragraphs.pop(0)
        # 标题单独占一行、被并进正文的情况
        if not chapter.title and chapter.paragraphs:
            candidate = chapter.paragraphs[0].strip()
            if TITLE_LINE.match(candidate):
                chapter.title = candidate
                chapter.paragraphs.pop(0)
        if chapter.paragraphs and chapter.paragraphs[0].strip() == chapter.title:
            chapter.paragraphs.pop(0)

    # 只剩广告标题行的伪章节直接丢弃
    return [chapter for chapter in chapters if chapter.chars >= 50]


def build_chapters(normalized_path: Path) -> tuple[list[Chapter], dict]:
    text = normalized_path.read_text(encoding="utf-8")
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    headings = parse_headings(lines)

    anomalies = {
        "headings": len(headings),
        "merged_headings": sum(1 for h in headings if "重复标题已合并" in h.warnings),
        "empty_sections": [],
        "duplicate_bodies": [],
        "number_conflicts": [],
        "src_num_missing": [],
        "sequence_jumps": [],
    }

    chapters: list[Chapter] = []
    last_volume = ""

    for index, heading in enumerate(headings):
        start = heading.pos + 1
        end = headings[index + 1].pos if index + 1 < len(headings) else len(lines)
        raw_paragraphs = lines[start:end]

        paragraphs: list[str] = []
        notes: list[str] = []
        removed_count = 0
        for raw in raw_paragraphs:
            result = classify_removed(raw)
            removed_count += len(result.removed)
            if result.text:
                paragraphs.append(result.text)
            elif result.is_note or result.removed:
                notes.append(raw[:200])

        if heading.volume:
            last_volume = heading.volume
        volume = last_volume or "未标注分卷"

        body_hash = sha1("\n".join(paragraphs))
        chapter = Chapter(
            seq=len(chapters) + 1,
            src_num=heading.num,
            volume=volume,
            title=heading.title,
            paragraphs=paragraphs,
            notes=notes,
            removed_count=removed_count,
            src_pos=heading.pos,
            body_hash=body_hash,
        )
        chapter.flags.extend(heading.warnings)

        if not paragraphs:
            chapter.flags.append("空章")
            anomalies["empty_sections"].append(
                {"seq": chapter.seq, "src_num": heading.num, "title": heading.title}
            )
        elif chapter.chars < 300:
            chapter.flags.append("短章")

        chapters.append(chapter)

    chapters = repair_chapter_structure(chapters)

    # 完全重复的正文只保留第一次出现
    seen: dict[str, Chapter] = {}
    kept: list[Chapter] = []
    for chapter in chapters:
        if chapter.body_hash in seen and chapter.chars > 100:
            original = seen[chapter.body_hash]
            chapter.dropped = True
            chapter.flags.append(f"重复正文(同第{original.seq}章)")
            anomalies["duplicate_bodies"].append(
                {
                    "seq": chapter.seq,
                    "src_num": chapter.src_num,
                    "title": chapter.title,
                    "duplicate_of_seq": original.seq,
                    "duplicate_of_src_num": original.src_num,
                }
            )
            continue
        seen[chapter.body_hash] = chapter
        kept.append(chapter)

    # 近似整章重复：来自不同版本的同一章，正文只有细微差异。
    # 先按开头 40 字分组，再在组内做 5-gram Jaccard 比较，保留先出现者。
    anomalies["near_duplicate_bodies"] = []
    groups: dict[str, list[Chapter]] = collections.defaultdict(list)
    for chapter in kept:
        key = _compare_text(chapter)[:40]
        if len(key) >= 30:
            groups[key].append(chapter)
    drop_set: set[int] = set()
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda item: item.seq)
        for index, left in enumerate(group):
            if id(left) in drop_set:
                continue
            left_shingles = _shingles(_compare_text(left))
            for right in group[index + 1 :]:
                if id(right) in drop_set:
                    continue
                ratio = right.chars / max(1, left.chars)
                if not (0.9 <= ratio <= 1.1):
                    continue
                similarity = _jaccard(left_shingles, _shingles(_compare_text(right)))
                if similarity < 0.86:
                    continue
                drop_set.add(id(right))
                right.dropped = True
                right.flags.append(f"近似重复正文(同第{left.seq}章)")
                anomalies["near_duplicate_bodies"].append(
                    {
                        "seq": right.seq,
                        "src_num": right.src_num,
                        "title": right.title,
                        "duplicate_of_seq": left.seq,
                        "similarity": round(similarity, 3),
                    }
                )
    kept = [chapter for chapter in kept if id(chapter) not in drop_set]

    for seq, chapter in enumerate(kept, start=1):
        chapter.seq = seq

    # 分卷以起点官方目录为准；源文件的分卷行错位，只作解析参考。
    anomalies["volume_alignment"] = align_volumes(kept)

    # 源编号冲突（同号不同文）
    by_num: dict[int, list[Chapter]] = collections.defaultdict(list)
    for chapter in kept:
        by_num[chapter.src_num].append(chapter)
    for number, items in by_num.items():
        if len(items) > 1:
            for chapter in items:
                chapter.flags.append("源编号冲突")
            anomalies["number_conflicts"].append(
                {
                    "src_num": number,
                    "chapters": [
                        {"seq": c.seq, "title": c.title, "chars": c.chars} for c in items
                    ],
                }
            )

    # 缺号与跳号（源编号只用来定位原文件，不作为最终编号）
    present = set(by_num)
    max_num = max(present)
    anomalies["src_num_missing"] = [
        number for number in range(1, max_num + 1) if number not in present
    ]
    for previous, current in zip(kept, kept[1:]):
        if current.src_num != previous.src_num + 1:
            current.flags.append("源编号跳变")
            anomalies["sequence_jumps"].append(
                {
                    "prev_seq": previous.seq,
                    "prev_src_num": previous.src_num,
                    "seq": current.seq,
                    "src_num": current.src_num,
                }
            )

    anomalies["kept"] = len(kept)
    anomalies["dropped_duplicates"] = len(chapters) - len(kept)
    anomalies["total_chars"] = sum(c.chars for c in kept)
    return kept, anomalies


def volume_ranges(chapters: list[Chapter]) -> list[dict]:
    ranges: list[dict] = []
    for chapter in chapters:
        if ranges and ranges[-1]["volume"] == chapter.volume:
            ranges[-1]["end_seq"] = chapter.seq
            ranges[-1]["chapters"] += 1
        else:
            ranges.append(
                {
                    "volume": chapter.volume,
                    "start_seq": chapter.seq,
                    "end_seq": chapter.seq,
                    "chapters": 1,
                }
            )
    return ranges


def write_chapter_markdown(chapter: Chapter, directory: Path) -> Path:
    path = directory / f"{chapter.seq:04d}.md"
    front = [
        "---",
        f"seq: {chapter.seq}",
        f"src_num: {chapter.src_num}",
        f"volume: {chapter.volume}",
        f"title: {chapter.title or '（无题）'}",
        f"chars: {chapter.chars}",
        f"flags: [{', '.join(chapter.flags)}]",
        "---",
        "",
        f"# {chapter.display_title}",
        "",
    ]
    body = "\n\n".join(chapter.paragraphs)
    path.write_text("\n".join(front) + body + "\n", encoding="utf-8")
    return path


def write_corpus(chapters: list[Chapter], anomalies: dict, source: str) -> dict:
    CANON_DIR.mkdir(parents=True, exist_ok=True)
    chapter_dir = CANON_CHAPTER_DIR
    chapter_dir.mkdir(parents=True, exist_ok=True)
    for old in chapter_dir.glob("*.md"):
        old.unlink()

    jsonl_lines = []
    text_parts = []
    for chapter in chapters:
        write_chapter_markdown(chapter, chapter_dir)
        payload = asdict(chapter)
        del payload["dropped"]
        payload["chars"] = chapter.chars
        jsonl_lines.append(payload)
        text_parts.append(chapter.display_title + "\n\n" + "\n\n".join(chapter.paragraphs))

    (CANON_DIR / "novel.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in jsonl_lines)
        + "\n",
        encoding="utf-8",
    )
    (CANON_DIR / "novel.txt").write_text("\n\n".join(text_parts) + "\n", encoding="utf-8")

    stats = {
        "source": source,
        "chapters": len(chapters),
        "chars": sum(c.chars for c in chapters),
        "avg_chars": round(sum(c.chars for c in chapters) / max(1, len(chapters))),
        "with_notes": sum(1 for c in chapters if c.notes),
        "flagged": sum(1 for c in chapters if c.flags),
    }
    index = {
        "stats": stats,
        "volumes": volume_ranges(chapters),
        "anomalies": anomalies,
        "chapters": [c.to_index() for c in chapters],
    }
    write_json(INDEX_DIR / "index.json", index)

    # 原始段落里的广告/感言单独留档，便于复查清洗规则
    notes_path = CORRECTIONS / "notes" / "removed_notes.jsonl"
    notes_path.parent.mkdir(parents=True, exist_ok=True)
    with notes_path.open("w", encoding="utf-8") as handle:
        for chapter in chapters:
            for note in chapter.notes:
                handle.write(
                    json.dumps({"seq": chapter.seq, "text": note}, ensure_ascii=False)
                    + "\n"
                )
    return index
