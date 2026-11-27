"""按起点官方目录对齐分卷。

底本源文件里的分卷行并不可靠：第 1–4 卷没有标记，第 5–9 卷的标记又落在
官方卷首之后（例如源文件把第五卷标在第 651 章，起点目录把第五卷定在
《委身之举》，底本第 596 章）。因此分卷以 `data/00_official/volumes.json`
为准，构建时用官方卷首章名重新切卷，源文件分卷行只作解析参考。
"""

from __future__ import annotations

import json
import re

from .textio import OFFICIAL_DIR, PROJECT_ROOT

VOLUME_SPEC_PATH = OFFICIAL_DIR / "volumes.json"

_PUNCT = re.compile(r"[\s\u3000·、，。！？：；,.!?:;\"'“”‘’（）()《》〈〉【】\[\]—－\-…]+")


def load_volumes() -> list[dict]:
    if not VOLUME_SPEC_PATH.exists():
        raise SystemExit(f"缺少官方分卷定义：{VOLUME_SPEC_PATH}")
    payload = json.loads(VOLUME_SPEC_PATH.read_text(encoding="utf-8"))
    volumes = payload.get("volumes") or []
    if len(volumes) != 11:
        raise SystemExit(f"官方分卷应为 11 卷，当前 {len(volumes)} 卷：{VOLUME_SPEC_PATH}")
    return volumes


def volume_label(volume: dict) -> str:
    return f"第{volume['number']}卷 {volume['name']}"


def normalize_title(title: str | None) -> str:
    return _PUNCT.sub("", title or "")


def _get(chapter, key: str):
    if isinstance(chapter, dict):
        return chapter.get(key, "")
    return getattr(chapter, key, "")


def _set_volume(chapter, value: str) -> None:
    if isinstance(chapter, dict):
        chapter["volume"] = value
    else:
        chapter.volume = value


def find_start(chapters, start_title: str, start: int = 0) -> int | None:
    """从 start 起找卷首章；只认向前，避免同名章把卷界拉回前面。"""
    needle = normalize_title(start_title)
    for index in range(start, len(chapters)):
        if normalize_title(_get(chapters[index], "title")) == needle:
            return index
    return None


def align_volumes(chapters) -> dict:
    """把官方 11 卷的卷名写入每章；找不到卷首时不改动任何章节。"""
    volumes = load_volumes()
    anchors: list[tuple[int, dict]] = []
    missing: list[dict] = []
    cursor = 0
    for volume in volumes:
        index = find_start(chapters, volume["start_title"], cursor)
        if index is None:
            missing.append(
                {
                    "number": volume["number"],
                    "label": volume_label(volume),
                    "start_title": volume["start_title"],
                }
            )
            continue
        anchors.append((index, volume))
        cursor = index + 1

    if missing:
        return {"applied": False, "missing": missing, "volumes": []}

    ranges: list[dict] = []
    for position, (index, volume) in enumerate(anchors):
        end = anchors[position + 1][0] - 1 if position + 1 < len(anchors) else len(chapters) - 1
        label = volume_label(volume)
        for chapter in chapters[index : end + 1]:
            _set_volume(chapter, label)
        ranges.append(
            {
                "number": volume["number"],
                "volume": label,
                "official_label": volume["official_label"],
                "official_start_num": volume["official_start_num"],
                "start_title": volume["start_title"],
                "start_seq": _get(chapters[index], "seq"),
                "end_seq": _get(chapters[end], "seq"),
                "chapters": end - index + 1,
            }
        )

    return {
        "applied": True,
        "source": str(VOLUME_SPEC_PATH.relative_to(PROJECT_ROOT)),
        "prefix_chapters": anchors[0][0],
        "missing": [],
        "volumes": ranges,
    }
