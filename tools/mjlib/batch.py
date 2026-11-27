"""逐批 AI 校勘的工作流：切批、校验、回写、留痕。

LLM（Cursor Agent 或子代理）读取 corrections/batches/in/*.json，
把每章改好的段落写入 corrections/batches/out/*.json，再由本模块校验回写。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .numerals import int_to_cn
from .textio import CORRECTIONS, PROOFREAD_DIR, read_json, sha1, write_json

BATCH_DIR = CORRECTIONS / "batches"
IN_DIR = BATCH_DIR / "in"
OUT_DIR = BATCH_DIR / "out"
STATE_PATH = BATCH_DIR / "state.json"
LOG_DIR = CORRECTIONS / "logs"
GUIDE_PATH = CORRECTIONS / "rules" / "proofread_guide.md"

INSTRUCTIONS = """你是《凡人修仙传》的校勘者。只修字词、标点、漏字、重复，不改剧情、不改文风、不增删情节。
要求：
1. 保留原段落顺序与叙事视角；可以合并/拆分明显错乱的段落，但总字数变化不得超过 10%。
2. 修正 OCR 错字、同音字、形近字、错别字、多余标点、半角标点；保留作者原有的口语与古白话。
3. 拿不准的地方保持原文，不要臆造；尤其不要改写人物名、功法名、地名。
4. 输出 JSON：{"id":"batch-xxxx","chapters":[{"seq":1,"hash":"...","paragraphs":["...","..."]}]}
5. hash 必须与输入一致；不要输出解释文字。"""


def load_state() -> dict:
    if STATE_PATH.exists():
        return read_json(STATE_PATH)
    return {"batches": {}}


def save_state(state: dict) -> None:
    write_json(STATE_PATH, state)


def load_proofread() -> list[dict]:
    path = PROOFREAD_DIR / "novel.jsonl"
    if not path.exists():
        raise SystemExit("缺少 data/40_proofread/novel.jsonl，先运行: python3 tools/mj.py fix")
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def save_proofread(chapters: list[dict]) -> None:
    with (PROOFREAD_DIR / "novel.jsonl").open("w", encoding="utf-8") as handle:
        for chapter in chapters:
            handle.write(json.dumps(chapter, ensure_ascii=False) + "\n")
    parts = []
    for chapter in chapters:
        (PROOFREAD_DIR / "chapters" / f"{chapter['seq']:04d}.md").write_text(
            render_chapter(chapter), encoding="utf-8"
        )
        parts.append(
            f"第{int_to_cn(chapter['seq'])}章 {chapter['title'] or '（无题）'}\n\n"
            + "\n\n".join(chapter["paragraphs"])
        )
    (PROOFREAD_DIR / "novel.txt").write_text("\n\n".join(parts) + "\n", encoding="utf-8")


def render_chapter(chapter: dict) -> str:
    front = [
        "---",
        f"seq: {chapter['seq']}",
        f"src_num: {chapter.get('src_num', chapter['seq'])}",
        f"volume: {chapter.get('volume', '')}",
        f"title: {chapter.get('title') or '（无题）'}",
        f"stage: {chapter.get('stage', 'ai-proofread')}",
        f"fixes: {chapter.get('fixes', 0)}",
        f"ai_edits: {chapter.get('ai_edits', 0)}",
        "---",
        "",
        f"# 第{int_to_cn(chapter['seq'])}章 {chapter.get('title') or '（无题）'}",
        "",
    ]
    return "\n".join(front) + "\n\n".join(chapter["paragraphs"]) + "\n"


def chapter_hash(chapter: dict) -> str:
    return sha1("\n\n".join(chapter["paragraphs"]))


def create_batches(size: int = 6, start: int = 1, end: int | None = None) -> list[str]:
    chapters = load_proofread()
    state = load_state()
    taken = {
        seq
        for batch in state["batches"].values()
        for seq in batch.get("chapters", [])
        if batch.get("status") != "rejected"
    }
    selected = [
        chapter
        for chapter in chapters
        if chapter["seq"] >= start
        and (end is None or chapter["seq"] <= end)
        and chapter["seq"] not in taken
    ]
    if not selected:
        print("没有待处理章节")
        return []

    IN_DIR.mkdir(parents=True, exist_ok=True)
    created = []
    next_index = state.get("next_index", 1)
    for offset in range(0, len(selected), size):
        chunk = selected[offset : offset + size]
        batch_id = f"batch-{next_index:04d}"
        next_index += 1
        payload = {
            "id": batch_id,
            "instructions": INSTRUCTIONS,
            "guide": str(GUIDE_PATH.relative_to(CORRECTIONS.parent)),
            "chapters": [
                {
                    "seq": chapter["seq"],
                    "title": chapter.get("title", ""),
                    "hash": chapter_hash(chapter),
                    "text": "\n\n".join(chapter["paragraphs"]),
                }
                for chapter in chunk
            ],
        }
        path = IN_DIR / f"{batch_id}.json"
        write_json(path, payload)
        state["batches"][batch_id] = {
            "status": "pending",
            "chapters": [chapter["seq"] for chapter in chunk],
            "file": str(path.relative_to(CORRECTIONS.parent)),
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        created.append(batch_id)
    state["next_index"] = next_index
    save_state(state)
    print(f"已创建 {len(created)} 个批次，共 {len(selected)} 章")
    for batch_id in created:
        print("  " + str(IN_DIR / f"{batch_id}.json"))
    return created


def _similar_length(before: str, after: str) -> bool:
    if not before:
        return not after
    ratio = len(after) / len(before)
    return 0.85 <= ratio <= 1.15


def apply_batch(path: Path, merge_source: bool = True) -> None:
    payload = read_json(path)
    batch_id = payload.get("id")
    state = load_state()
    record = state["batches"].get(batch_id)
    if not record:
        raise SystemExit(f"未知批次: {batch_id}")
    if record["status"] == "applied":
        raise SystemExit(f"批次已应用: {batch_id}")

    chapters = load_proofread()
    by_seq = {chapter["seq"]: chapter for chapter in chapters}
    expected = set(record["chapters"])
    returned = set()
    seen = set()
    edits = []
    log_rows = []

    for item in payload.get("chapters", []):
        seq = item.get("seq")
        if seq not in expected:
            raise SystemExit(f"{batch_id}: 章节 {seq} 不属于该批次")
        chapter = by_seq[seq]
        returned.add(seq)
        if chapter_hash(chapter) != item.get("hash"):
            raise SystemExit(f"{batch_id}: 第{seq}章 hash 不匹配，可能已被修改，请重新切批")
        paragraphs = item.get("paragraphs")
        if not isinstance(paragraphs, list) or not all(isinstance(p, str) for p in paragraphs):
            raise SystemExit(f"{batch_id}: 第{seq}章 paragraphs 格式错误")
        paragraphs = [p.strip() for p in paragraphs if p.strip()]
        before = "\n\n".join(chapter["paragraphs"])
        after = "\n\n".join(paragraphs)
        if not _similar_length(before, after):
            raise SystemExit(
                f"{batch_id}: 第{seq}章字数变化过大 {len(before)} -> {len(after)}，拒绝写入"
            )
        if before != after:
            chapter["paragraphs"] = paragraphs
            chapter["stage"] = "ai-proofread"
            chapter["ai_edits"] = chapter.get("ai_edits", 0) + 1
            seen.add(seq)
            edits.append(seq)
            log_rows.append(
                {
                    "batch": batch_id,
                    "seq": seq,
                    "before_chars": len(before),
                    "after_chars": len(after),
                    "before": before,
                    "after": after,
                }
            )

    missing = expected - returned
    if missing:
        print(f"注意：批次中有 {len(missing)} 章未改动或未返回: {sorted(missing)}")

    save_proofread(chapters)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with (LOG_DIR / f"{batch_id}.jsonl").open("w", encoding="utf-8") as handle:
        for row in log_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    record["status"] = "applied"
    record["applied_at"] = datetime.now().isoformat(timespec="seconds")
    record["edited_chapters"] = edits
    save_state(state)
    print(f"{batch_id}: 回写 {len(edits)} 章，日志 corrections/logs/{batch_id}.jsonl")

    if merge_source and edits:
        from . import merge as merge_mod

        try:
            merge_mod.merge()
        except SystemExit as error:
            print(
                "批次已写入校勘稿，但合并回原文失败："
                f"{error}\n修正后可单独运行: python3 tools/mj.py merge"
            )
            raise


def status() -> None:
    state = load_state()
    if not state["batches"]:
        print("尚无批次")
        return
    counter: dict[str, int] = {}
    for batch in state["batches"].values():
        counter[batch["status"]] = counter.get(batch["status"], 0) + 1
    print("批次状态:", ", ".join(f"{key}={value}" for key, value in counter.items()))
    for batch_id, record in state["batches"].items():
        marks = ",".join(str(n) for n in record["chapters"])
        print(f"  {batch_id}  {record['status']:<8}  {marks}")
