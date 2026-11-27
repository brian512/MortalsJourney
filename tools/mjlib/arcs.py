"""人界篇 / 灵界篇的划分常量与判定。

列传按原著的两大叙事阶段分篇：

- 人界篇：第 1–1263 章（七玄门、天南、乱星海、大晋）
- 灵界篇：第 1264–2439 章（初入灵界、灵界百族、魔界之战、真仙降世）

篇界按起点官方第八卷《初入灵界》的卷首切分：第 1263 章《进入节点》还在人界，
第 1264 章《陌生之地》已落到灵界。

人物归属以词表里的 ``arc`` 字段为准；没有写 ``arc`` 时，按 ``tags`` 兜底。
登记在某一篇的人物，如果故事延续到另一篇，用 ``cross: true`` 标注；
目录仍然只放一处，避免同一人物维护两份。
"""

from __future__ import annotations

ARC_ORDER = ("人界", "灵界")
ARC_LABEL = {"人界": "人界篇", "灵界": "灵界篇"}
ARC_START = {"人界": 1, "灵界": 1264}
ARC_END = {"人界": 1263, "灵界": 2439}
ARC_RANGE = {
    "人界": f"第 {ARC_START['人界']}–{ARC_END['人界']} 章",
    "灵界": f"第 {ARC_START['灵界']}–{ARC_END['灵界']} 章",
}
ARC_DESC = {
    "人界": "七玄门、天南、乱星海、大晋；动画“红尘劫”一段也在本篇。",
    "灵界": "初入灵界、灵界百族、魔界之战、真仙降世。",
}

# tags 里出现这些大类时，缺省归入灵界篇。
SPIRIT_TAGS = {
    "灵界",
    "魔族",
    "妖族",
    "器灵",
    "灵兽",
    "灵虫",
    "傀儡",
    "真仙",
    "真灵",
}

def normalize_arc(value: str | None) -> str | None:
    """把“人界篇/灵界篇/人界/灵界”统一成“人界/灵界”。"""
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("篇"):
        text = text[:-1]
    return text if text in ARC_LABEL else None


def arc_of(entry: dict) -> str:
    """返回人物归属篇目；显式 arc 优先，其次按 tags 兜底。"""
    explicit = normalize_arc(entry.get("arc"))
    if explicit:
        return explicit
    tags = set(entry.get("tags", []))
    if tags & SPIRIT_TAGS:
        return "灵界"
    return "人界"


def in_arc(seq: int, arc: str) -> bool:
    normalized = normalize_arc(arc) or "人界"
    return ARC_START[normalized] <= seq <= ARC_END[normalized]
