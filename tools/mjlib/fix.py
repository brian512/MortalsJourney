"""高置信机械校勘：把规则应用到可读底本，产出校勘工作稿。"""

from __future__ import annotations

import collections
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .numerals import int_to_cn
from .textio import CANON_DIR, CORRECTIONS, PROOFREAD_DIR, read_json, write_json

RULES_PATH = CORRECTIONS / "rules" / "safe_fixes.json"


@dataclass
class Rule:
    id: str
    pattern: re.Pattern
    replace: str
    note: str


def load_rules() -> list[Rule]:
    payload = read_json(RULES_PATH)
    return [
        Rule(
            id=item["id"],
            pattern=re.compile(item["pattern"]),
            replace=item["replace"],
            note=item.get("note", ""),
        )
        for item in payload["rules"]
    ]


def apply_rules(text: str, rules: list[Rule]) -> tuple[str, list[dict]]:
    changes: list[dict] = []
    for rule in rules:
        matches = list(rule.pattern.finditer(text))
        if not matches:
            continue
        for match in matches:
            start = max(0, match.start() - 10)
            end = min(len(text), match.end() + 10)
            changes.append(
                {
                    "rule": rule.id,
                    "before": match.group(0),
                    "after": rule.replace,
                    "context": text[start:end],
                }
            )
        text = rule.pattern.sub(rule.replace, text)
    return text, changes


def render_chapter(chapter: dict, paragraphs: list[str], fixes: int) -> str:
    flags = [flag for flag in chapter.get("flags", []) if not flag.startswith("重复")]
    front = [
        "---",
        f"seq: {chapter['seq']}",
        f"src_num: {chapter['src_num']}",
        f"volume: {chapter['volume']}",
        f"title: {chapter['title'] or '（无题）'}",
        f"stage: safe-fixes",
        f"fixes: {fixes}",
        f"flags: [{', '.join(flags)}]",
        "---",
        "",
        f"# 第{int_to_cn(chapter['seq'])}章 {chapter['title'] or '（无题）'}",
        "",
    ]
    return "\n".join(front) + "\n\n".join(paragraphs) + "\n"


def run(dry_run: bool = False, only_rule: str | None = None, only_seq: int | None = None) -> dict:
    rules = load_rules()
    if only_rule:
        rules = [rule for rule in rules if rule.id == only_rule]
        if not rules:
            raise SystemExit(f"没有规则: {only_rule}")

    chapter_dir = PROOFREAD_DIR / "chapters"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    if not dry_run and only_seq is None:
        for old in chapter_dir.glob("*.md"):
            old.unlink()

    counts: collections.Counter = collections.Counter()
    examples: dict[str, list[dict]] = collections.defaultdict(list)
    all_changes: list[dict] = []
    total_changes = 0
    changed_chapters = 0
    text_parts: list[str] = []
    jsonl_rows: list[dict] = []

    with (CANON_DIR / "novel.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            chapter = json.loads(line)
            if only_seq is not None and chapter["seq"] != only_seq:
                continue
            paragraphs = []
            chapter_changes = []
            for paragraph in chapter["paragraphs"]:
                new_text, changes = apply_rules(paragraph, rules)
                paragraphs.append(new_text)
                for change in changes:
                    change["seq"] = chapter["seq"]
                    chapter_changes.append(change)
                    all_changes.append(change)
                    counts[change["rule"]] += 1
                    if len(examples[change["rule"]]) < 5:
                        examples[change["rule"]].append(change)
            total_changes += len(chapter_changes)
            if chapter_changes:
                changed_chapters += 1

            text_parts.append(
                f"第{int_to_cn(chapter['seq'])}章 {chapter['title'] or '（无题）'}\n\n"
                + "\n\n".join(paragraphs)
            )
            flags = [flag for flag in chapter.get("flags", []) if not flag.startswith("重复")]
            payload = {
                "seq": chapter["seq"],
                "src_num": chapter["src_num"],
                "volume": chapter["volume"],
                "title": chapter["title"],
                "paragraphs": paragraphs,
                "flags": flags,
                "stage": "safe-fixes",
                "fixes": len(chapter_changes),
            }
            jsonl_rows.append(payload)
            if not dry_run:
                (chapter_dir / f"{chapter['seq']:04d}.md").write_text(
                    render_chapter(chapter, paragraphs, len(chapter_changes)), encoding="utf-8"
                )

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "rules": [rule.id for rule in rules],
        "changed_chapters": changed_chapters,
        "replacements": total_changes,
        "by_rule": dict(counts),
        "dry_run": dry_run,
    }

    if dry_run:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return summary

    if only_seq is None:
        (PROOFREAD_DIR / "novel.txt").write_text("\n\n".join(text_parts) + "\n", encoding="utf-8")
        write_json(PROOFREAD_DIR / "state.json", summary)
        with (PROOFREAD_DIR / "changes.jsonl").open("w", encoding="utf-8") as handle:
            for row in all_changes:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        with (PROOFREAD_DIR / "novel.jsonl").open("w", encoding="utf-8") as handle:
            for row in jsonl_rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    report = render_report(summary, examples)
    report_path = PROOFREAD_DIR / "安全修订说明.md"
    report_path.write_text(report, encoding="utf-8")

    print(f"校勘工作稿: {PROOFREAD_DIR}")
    print(f"改动章节: {changed_chapters}，替换: {total_changes}")
    for rule_id, count in counts.most_common():
        print(f"  {rule_id}: {count}")
    return summary


def render_report(summary: dict, examples: dict[str, list[dict]]) -> str:
    lines = [
        "# 高置信机械校勘说明",
        "",
        f"- 生成时间：{summary['generated_at']}",
        f"- 改动章节：{summary['changed_chapters']}",
        f"- 替换总数：{summary['replacements']}",
        "",
        "## 规则命中",
        "",
        "| 规则 | 次数 | 示例 |",
        "|---|---|---|",
    ]
    for rule_id, count in sorted(summary["by_rule"].items(), key=lambda kv: -kv[1]):
        sample = examples.get(rule_id, [{}])[0]
        context = sample.get("context", "").replace("\n", " ")
        lines.append(f"| {rule_id} | {count} | …{context}… |")
    lines.extend(
        [
            "",
            "## 说明",
            "",
            "这一层只处理可以唯一定位的错字、异体字与半角标点。",
            "语义层面的漏字、错词、重复段与标点误用，进入 `mj batch` 的逐批 AI 校勘。",
            "",
        ]
    )
    return "\n".join(lines) + "\n"
