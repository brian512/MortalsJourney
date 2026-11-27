"""把校勘稿的改动合并回原文，并重建章节、索引与底本。

校勘分两层落盘：`mj fix` / `mj batch apply` 先写到 `data/40_proofread/`，
本模块再把校勘稿与底本的差异逐段映射回 `原著/原文/`，然后重跑
`build`，让 `原著/章节/`、`data/20_canon/`、`原著/索引/` 与原文一致。

映射只做字符级替换：拿底本段落与校勘段落做 difflib 对比，再把差异
落到原文对应行。原文行里夹带的广告、乱码原样保留，由 build 的清洗层
处理；合并后会重新跑一遍清洗，校验结果与校勘稿完全一致。
"""

from __future__ import annotations

import difflib
import hashlib
import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from .build import build_chapters, normalize_raw, write_corpus
from .clean import classify_removed
from .headings import parse_headings
from . import index_export
from .textio import CORRECTIONS, NORMALIZED_DIR, PROOFREAD_DIR, CANON_DIR, RAW_DIR

BACKUP_DIR = RAW_DIR / "备份"
LOG_DIR = CORRECTIONS / "logs"
ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "gbk")


def default_raw() -> Path:
    candidates = sorted(RAW_DIR.glob("*.txt"))
    if not candidates:
        raise SystemExit(f"未找到原始文本：{RAW_DIR}")
    return candidates[0]


def _load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _decode(data: bytes) -> tuple[str, str]:
    for encoding in ENCODINGS:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        # 无 BOM 的 UTF-8 不记成 utf-8-sig，否则回写会凭空多出 BOM
        if encoding == "utf-8-sig" and not data.startswith(b"\xef\xbb\xbf"):
            return text, "utf-8"
        return text, encoding
    raise SystemExit("无法识别原文编码")


def _index_map(source: str, target: str) -> dict[int, int]:
    """source 的字符下标 -> target 的字符下标（仅 equal 块）。"""
    matcher = difflib.SequenceMatcher(None, source, target, autojunk=False)
    mapping: dict[int, int] = {}
    for tag, i1, i2, j1, _ in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                mapping[i1 + offset] = j1 + offset
    return mapping


def apply_paragraph_edits(raw_line: str, canon: str, proof: str) -> str:
    """把 canon -> proof 的字符改动落到 raw_line 上。"""
    if raw_line == canon:
        return proof

    cmap = _index_map(canon, raw_line)
    matcher = difflib.SequenceMatcher(None, canon, proof, autojunk=False)
    operations: list[tuple[int, int, str]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        replacement = proof[j1:j2]
        if i1 == i2:  # 插入
            position = cmap.get(i1)
            if position is None:
                position = cmap[i1 - 1] + 1 if i1 > 0 and (i1 - 1) in cmap else 0
            operations.append((position, position, replacement))
            continue

        mapped = [cmap[index] for index in range(i1, i2) if index in cmap]
        if mapped:
            start, end = mapped[0], mapped[-1] + 1
        elif i1 > 0 and (i1 - 1) in cmap:
            start = end = cmap[i1 - 1] + 1
        elif i2 in cmap:
            start = end = cmap[i2]
        else:
            raise ValueError(f"无法映射改动：{canon[i1:i2]!r} -> {replacement!r}")
        operations.append((start, end, replacement))

    result = raw_line
    for start, end, replacement in sorted(
        operations, key=lambda item: (item[0], item[1]), reverse=True
    ):
        result = result[:start] + replacement + result[end:]
    return result


def _chapter_segments(lines: list[str], headings) -> dict[int, list[str]]:
    """标题行位置 -> 该章原文行（不含标题行）。"""
    segments: dict[int, list[str]] = {}
    for index, heading in enumerate(headings):
        end = headings[index + 1].pos if index + 1 < len(headings) else len(lines)
        segments[heading.pos] = lines[heading.pos + 1 : end]
    return segments


def merge(dry_run: bool = False, raw_path: Path | None = None) -> dict:
    raw_path = raw_path or default_raw()
    canon = _load_jsonl(CANON_DIR / "novel.jsonl")
    proof = _load_jsonl(PROOFREAD_DIR / "novel.jsonl")
    if [item["seq"] for item in canon] != [item["seq"] for item in proof]:
        raise SystemExit("底本与校勘稿章节不一致，先重建底本或重新切批")

    original_bytes = raw_path.read_bytes()
    text, encoding = _decode(original_bytes)
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    stripped = [line.strip() for line in lines]

    # 与 build.normalize_raw 一致：逐行去空白，保留非空行
    compact = [(index, line) for index, line in enumerate(stripped) if line]
    normalized_lines = [line for _, line in compact]
    headings = parse_headings(normalized_lines)
    segments = _chapter_segments(normalized_lines, headings)

    # 用当前原文的分行结果建章，避免依赖上一次 build 的归一化缓存
    with tempfile.NamedTemporaryFile(
        "w", suffix=".txt", encoding="utf-8", delete=False
    ) as handle:
        handle.write("\n".join(normalized_lines) + "\n")
        snapshot = Path(handle.name)
    try:
        chapters, _ = build_chapters(snapshot)
    finally:
        snapshot.unlink(missing_ok=True)
    if [chapter.seq for chapter in chapters] != [item["seq"] for item in proof]:
        raise SystemExit("底本分章与校勘稿不一致，先重新运行 build")

    changed_chapters = 0
    changed_paragraphs = 0
    log_rows: list[dict] = []
    mismatches: list[str] = []

    for chapter in chapters:
        staged = proof[chapter.seq - 1]
        if chapter.title != staged.get("title"):
            raise SystemExit(f"第{chapter.seq}章标题被改动，标题回写尚未支持")
        if chapter.paragraphs == staged["paragraphs"]:
            continue
        if len(chapter.paragraphs) != len(staged["paragraphs"]):
            raise SystemExit(
                f"第{chapter.seq}章段落数不一致 "
                f"({len(chapter.paragraphs)} -> {len(staged['paragraphs'])})，"
                "暂不支持整段合并/拆分回写，请把该章拆成字符级改动"
            )
        segment = segments[chapter.src_pos]
        # compact 与 normalized_lines 一一对应，标题在 compact 中的下标就是 src_pos
        raw_indices = [
            raw_index
            for raw_index, _ in compact[chapter.src_pos + 1 : chapter.src_pos + 1 + len(segment)]
        ]

        cursor = 0
        edits = 0
        for para_index, (before, after) in enumerate(
            zip(chapter.paragraphs, staged["paragraphs"])
        ):
            if before == after:
                continue
            found = None
            for offset in range(cursor, len(segment)):
                if classify_removed(segment[offset]).text == before:
                    found = offset
                    break
            if found is None:
                raise SystemExit(f"第{chapter.seq}章第{para_index + 1}段在原文中找不到对应行")
            cursor = found + 1
            raw_index = raw_indices[found]
            raw_line = lines[raw_index]
            leading = raw_line[: len(raw_line) - len(raw_line.lstrip())]
            trailing = raw_line[len(raw_line.rstrip()) :]
            new_line = apply_paragraph_edits(raw_line.strip(), before, after)
            cleaned = classify_removed(new_line).text
            if cleaned != after:
                mismatches.append(
                    f"第{chapter.seq}章第{para_index + 1}段：清洗后仍与校勘稿不同"
                )
                continue
            lines[raw_index] = leading + new_line + trailing
            edits += 1
        if edits:
            changed_chapters += 1
            changed_paragraphs += edits
            log_rows.append({"seq": chapter.seq, "paragraphs": edits})

    if mismatches:
        raise SystemExit("合并中止：\n" + "\n".join(mismatches[:20]))

    summary = {
        "chapters": changed_chapters,
        "paragraphs": changed_paragraphs,
        "raw": str(raw_path),
        "encoding": encoding,
        "before_sha1": hashlib.sha1(original_bytes).hexdigest(),
    }
    print(
        f"待合并：{changed_chapters} 章 / {changed_paragraphs} 段 "
        f"（{encoding}, {newline!r}）"
    )
    if dry_run:
        print("dry-run：未写入文件")
        return summary

    if not changed_chapters:
        print("校勘稿与底本一致，无需合并")
        return summary

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"{raw_path.stem}.合并前-{stamp}{raw_path.suffix}"
    shutil.copy2(raw_path, backup)

    new_text = newline.join(lines)
    raw_path.write_bytes(new_text.encode(encoding))

    try:
        normalize_raw(raw_path)
        chapters, anomalies = build_chapters(NORMALIZED_DIR / "novel.txt")
        write_corpus(chapters, anomalies, source=str(raw_path))
        index_export.export()
        _verify(chapters, proof)
    except BaseException:
        print("合并失败，恢复原文并重建……")
        shutil.copy2(backup, raw_path)
        normalize_raw(raw_path)
        chapters, anomalies = build_chapters(NORMALIZED_DIR / "novel.txt")
        write_corpus(chapters, anomalies, source=str(raw_path))
        index_export.export()
        raise

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"merge-{stamp}.jsonl"
    with log_path.open("w", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "event": "merge",
                    "at": datetime.now().isoformat(timespec="seconds"),
                    "raw": str(raw_path),
                    "backup": str(backup),
                    "chapters": changed_chapters,
                    "paragraphs": changed_paragraphs,
                },
                ensure_ascii=False,
            )
            + "\n"
        )
        for row in log_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    _mark_state(
        chapters=changed_chapters,
        paragraphs=changed_paragraphs,
        backup=backup,
        log_path=log_path,
    )

    summary["backup"] = str(backup)
    summary["log"] = str(log_path)
    print(f"已回写原文：{raw_path}")
    print(f"备份：{backup}")
    print(f"日志：{log_path}")
    print("已重建 原著/章节、data/20_canon、原著/索引")
    return summary


def _mark_state(chapters: int, paragraphs: int, backup: Path, log_path: Path) -> None:
    state_path = PROOFREAD_DIR / "state.json"
    if not state_path.exists():
        return
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["merged_to_source"] = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "chapters": chapters,
        "paragraphs": paragraphs,
        "backup": str(backup),
        "log": str(log_path),
    }
    state_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _verify(chapters, proof: list[dict]) -> None:
    if len(chapters) != len(proof):
        raise SystemExit(f"重建后章节数 {len(chapters)} 与校勘稿 {len(proof)} 不一致")
    for chapter in chapters:
        staged = proof[chapter.seq - 1]
        if chapter.paragraphs != staged["paragraphs"]:
            raise SystemExit(f"第{chapter.seq}章重建后正文与校勘稿不一致")
        if chapter.title != staged.get("title"):
            raise SystemExit(f"第{chapter.seq}章重建后标题与校勘稿不一致")
