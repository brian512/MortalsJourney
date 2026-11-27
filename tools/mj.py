#!/usr/bin/env python3
"""凡人工坊命令行工具。

用法示例：
    python3 tools/mj.py build
    python3 tools/mj.py audit
    python3 tools/mj.py status
    python3 tools/mj.py chapter 128
    python3 tools/mj.py search 掌天瓶
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mjlib import audit as audit_mod  # noqa: E402
from mjlib import characters as characters_mod  # noqa: E402
from mjlib import fix as fix_mod  # noqa: E402
from mjlib import batch as batch_mod  # noqa: E402
from mjlib import biographies as bio_mod  # noqa: E402
from mjlib import merge as merge_mod  # noqa: E402
from mjlib import official as official_mod  # noqa: E402
from mjlib import index_export  # noqa: E402
from mjlib.build import build_chapters, normalize_raw, write_corpus  # noqa: E402
from mjlib.textio import (  # noqa: E402
    CANON_DIR,
    INDEX_DIR,
    NORMALIZED_DIR,
    PROOFREAD_DIR,
    RAW_DIR,
    read_json,
)


def default_raw() -> Path:
    candidates = sorted(RAW_DIR.glob("*.txt"))
    if not candidates:
        raise SystemExit(f"未找到原始文本：{RAW_DIR}")
    return candidates[0]


def cmd_ingest(args: argparse.Namespace) -> None:
    raw = Path(args.raw) if args.raw else default_raw()
    output, stats = normalize_raw(raw)
    print(f"已输出: {output}")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def cmd_build(args: argparse.Namespace) -> None:
    raw = Path(args.raw) if args.raw else default_raw()
    normalized = NORMALIZED_DIR / "novel.txt"
    if args.force or not normalized.exists():
        _, stats = normalize_raw(raw)
        print(f"归一化完成: {stats}")
    chapters, anomalies = build_chapters(normalized)
    index = write_corpus(chapters, anomalies, source=str(raw))
    stats = index["stats"]
    print(f"章节: {stats['chapters']}  字数: {stats['chars']:,}  平均章长: {stats['avg_chars']}")
    print(f"目录: {CANON_DIR}")
    print(f"索引: {INDEX_DIR / 'index.json'}")
    index_export.export()
    print(
        "异常: 空章 {} / 短章 {} / 同号不同文 {} / 缺号 {} / 整章重复 {}".format(
            len(anomalies["empty_sections"]),
            sum(1 for c in index["chapters"] if "短章" in c["flags"]),
            len(anomalies["number_conflicts"]),
            len(anomalies["src_num_missing"]),
            len(anomalies["duplicate_bodies"]),
        )
    )


def cmd_audit(args: argparse.Namespace) -> None:
    audit_mod.run()


def cmd_status(args: argparse.Namespace) -> None:
    index_path = INDEX_DIR / "index.json"
    if not index_path.exists():
        raise SystemExit("尚未构建底本，先运行: python3 tools/mj.py build")
    index = read_json(index_path)
    stats = index["stats"]
    print(f"底本: {CANON_DIR / 'novel.txt'}")
    print(f"章节: {stats['chapters']}  字数: {stats['chars']:,}  平均章长: {stats['avg_chars']}")
    for volume in index["volumes"]:
        print(
            f"  {volume['volume']}: 第{volume['start_seq']}–{volume['end_seq']}章 "
            f"({volume['chapters']}章)"
        )
    print(f"标记章节: {stats['flagged']}")


def _chapter_path(proofread: bool) -> Path:
    base = PROOFREAD_DIR if proofread else CANON_DIR
    return base / "novel.jsonl"


def cmd_chapter(args: argparse.Namespace) -> None:
    path = _chapter_path(args.proofread)
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            chapter = json.loads(line)
            if chapter["seq"] == args.seq:
                print(chapter.get("title", ""))
                print("=" * 40)
                print("\n\n".join(chapter["paragraphs"]))
                return
    raise SystemExit(f"没有第 {args.seq} 章")


def cmd_search(args: argparse.Namespace) -> None:
    needle = args.keyword
    limit = args.limit
    found = 0
    path = _chapter_path(args.proofread)
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            chapter = json.loads(line)
            for paragraph in chapter["paragraphs"]:
                if needle in paragraph:
                    print(f"第{chapter['seq']}章 《{chapter.get('title', '')}》")
                    start = max(0, paragraph.find(needle) - 30)
                    print("  " + paragraph[start : start + 100])
                    found += 1
                    break
            if found >= limit:
                break
    print(f"命中 {found} 章（上限 {limit}）")


def cmd_index(args: argparse.Namespace) -> None:
    index_export.export()


def cmd_merge(args: argparse.Namespace) -> None:
    merge_mod.merge(dry_run=args.dry_run, raw_path=Path(args.raw) if args.raw else None)


def cmd_official(args: argparse.Namespace) -> None:
    official_mod.compare(write=True)


def cmd_bio(args: argparse.Namespace) -> None:
    if args.name:
        path = bio_mod.ensure_character(args.name)
        print(f"已创建/确认: {path}")
    else:
        bio_mod.ensure_all()


def cmd_fix(args: argparse.Namespace) -> None:
    fix_mod.run(dry_run=args.dry_run, only_rule=args.rule, only_seq=args.seq)


def cmd_batch(args: argparse.Namespace) -> None:
    if args.batch_command == "new":
        batch_mod.create_batches(size=args.size, start=args.start, end=args.end)
    elif args.batch_command == "apply":
        batch_mod.apply_batch(Path(args.path), merge_source=not args.no_merge)
    else:
        batch_mod.status()


def cmd_characters(args: argparse.Namespace) -> None:
    characters_mod.run()


def cmd_timeline(args: argparse.Namespace) -> None:
    characters_mod.timeline(args.name)


def cmd_diff(args: argparse.Namespace) -> None:
    import difflib

    def load(path: Path):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                chapter = json.loads(line)
                if chapter["seq"] == args.seq:
                    return chapter["paragraphs"]
        raise SystemExit(f"第 {args.seq} 章不存在: {path}")

    before = load(CANON_DIR / "novel.jsonl")
    after = load(PROOFREAD_DIR / "novel.jsonl")
    diff = difflib.unified_diff(
        before, after, fromfile="canon", tofile="proofread", lineterm=""
    )
    print("\n".join(diff) or "两稿一致")


def main() -> None:
    parser = argparse.ArgumentParser(description="凡人工坊工具")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="原始文件转 UTF-8 并归一化")
    ingest.add_argument("--raw", help="原始 txt 路径")
    ingest.set_defaults(func=cmd_ingest)

    build = sub.add_parser("build", help="分章、清洗、生成可读底本")
    build.add_argument("--raw", help="原始 txt 路径")
    build.add_argument("--force", action="store_true", help="强制重新归一化")
    build.set_defaults(func=cmd_build)

    audit = sub.add_parser("audit", help="生成校勘审计报告")
    audit.set_defaults(func=cmd_audit)

    status = sub.add_parser("status", help="查看当前底本状态")
    status.set_defaults(func=cmd_status)

    chapter = sub.add_parser("chapter", help="输出指定章正文")
    chapter.add_argument("seq", type=int)
    chapter.add_argument("--proofread", action="store_true", help="从校勘工作稿读取")
    chapter.set_defaults(func=cmd_chapter)

    batch = sub.add_parser("batch", help="逐批 AI 校勘工作流")
    batch_sub = batch.add_subparsers(dest="batch_command", required=True)
    batch_new = batch_sub.add_parser("new", help="切分待校勘批次")
    batch_new.add_argument("--size", type=int, default=6)
    batch_new.add_argument("--start", type=int, default=1)
    batch_new.add_argument("--end", type=int)
    batch_new.set_defaults(func=cmd_batch)
    batch_apply = batch_sub.add_parser("apply", help="校验并回写 LLM 结果")
    batch_apply.add_argument("path")
    batch_apply.add_argument(
        "--no-merge", action="store_true", help="只写入校勘稿，不合并回原文"
    )
    batch_apply.set_defaults(func=cmd_batch)
    batch_status = batch_sub.add_parser("status", help="查看批次状态")
    batch_status.set_defaults(func=cmd_batch)

    index_cmd = sub.add_parser("index", help="导出原著目录/CSV/JSON 索引")
    index_cmd.set_defaults(func=cmd_index)

    official_cmd = sub.add_parser("official", help="比对起点官方章节目录与缺章")
    official_cmd.set_defaults(func=cmd_official)

    merge_cmd = sub.add_parser("merge", help="把校勘稿改动合并回原文并重建底本")
    merge_cmd.add_argument("--dry-run", action="store_true", help="只统计不写文件")
    merge_cmd.add_argument("--raw", help="原始 txt 路径")
    merge_cmd.set_defaults(func=cmd_merge)

    bio = sub.add_parser("bio", help="按人界篇/灵界篇生成人物目录与人物志骨架")
    bio.add_argument("--name", help="只创建某个人物")
    bio.set_defaults(func=cmd_bio)

    fix = sub.add_parser("fix", help="应用高置信机械校勘规则")
    fix.add_argument("--dry-run", action="store_true", help="只统计不写文件")
    fix.add_argument("--rule", help="只应用某条规则")
    fix.add_argument("--seq", type=int, help="只处理某一章")
    fix.set_defaults(func=cmd_fix)

    characters = sub.add_parser("characters", help="生成人物索引（按篇分组）")
    characters.set_defaults(func=cmd_characters)

    timeline = sub.add_parser("timeline", help="查看人物出场时间线")
    timeline.add_argument("name")
    timeline.set_defaults(func=cmd_timeline)

    search = sub.add_parser("search", help="全文检索")
    search.add_argument("keyword")
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--proofread", action="store_true", help="检索校勘工作稿")
    search.set_defaults(func=cmd_search)

    diff = sub.add_parser("diff", help="对比某章底本与校勘稿")
    diff.add_argument("seq", type=int)
    diff.set_defaults(func=cmd_diff)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
