"""章节标题识别与规范化。

原始语料的标题极不规范：分卷前缀、缺「第」、编号重复、广告后缀、
逐位数字（三零四）混用。这里的策略是：宁可漏认，不把正文误认成标题。
漏认的标题会作为上一章的正文保留，并在审计报告中暴露。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

from .numerals import NUM_CHARS, cn_to_int

NUM_RE = rf"[{NUM_CHARS}]{{1,9}}"

# 分卷名里不能出现数字，否则「第十卷魔界之战一千九百七十一章」会被贪婪吃掉编号
VOLUME_NAME = r"[^\s第0-9０-９一二三四五六七八九十百千万零两]{0,10}"

HEADING_RE = re.compile(
    rf"^(?:第?([一二三四五六七八九十]{{1,3}})卷\s*({VOLUME_NAME}))?"
    rf"第?\s*({NUM_RE})\s*章\s*(.*)$"
)

CHAPTER_MARKER = re.compile(rf"第?\s*({NUM_RE})\s*章")
VOLUME_PREFIX = re.compile(r"^第?\s*([一二三四五六七八九十]{1,3})\s*卷\s*(.*)$")

# 明显是作者感言/更新说明的短行，不能当标题
NOTE_KEYWORDS = re.compile(
    r"更新|月票|推荐票|推荐|书友|求票|求收藏|打赏|订阅|章节|网址|"
    r"熬夜|上传|码字|抱歉|今天|明天|今晚|大家|书评|收藏|PS|ps|"
    r"请看|未完|这一章|上一章|下一章|接上|请假|补更|加更|感言|上架"
)

BAD_TITLE_PUNCT = re.compile(r"[，。！？：；]")
TRAILING_GREETING = re.compile(r"[（(][^（）()]{0,40}(?:书友|中秋|新年|快乐|祝|大家|PS|ps)[^（）()]{0,40}[）)]\s*$")
AD_SUFFIX = re.compile(
    r"(?:[，,、\s]*(?:到网址|请记住本站|最新章节|全文阅读|手机阅读|更新最快|"
    r"www\.[A-Za-z0-9./-]+|https?://\S+))+\s*$"
)
ASCII_NOISE = re.compile(r"[A-Za-z]+[0-9]*|\*{1,3}|_{1,3}")

VOLUME_CANON = {
    "七玄门风云": "七玄门风云",
    "初踏修仙路": "初踏修仙路",
    "魔道入侵": "魔道入侵",
    "风起海外": "风起海外",
    "名震一方": "名震一方",
    "通天灵宝": "通天灵宝",
    "纵横人界": "纵横人界",
    "初入灵界": "初入灵界",
    "灵界百族": "灵界百族",
    "灵界百": "灵界百族",
    "魔界之战": "魔界之战",
    "真仙降世": "真仙降世",
    "真仙降临": "真仙降世",
    "真仙降": "真仙降世",
}


@dataclass
class Heading:
    pos: int
    raw: str
    num: int
    title: str
    volume: str = ""
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def canon_volume_name(name: str) -> str | None:
    """把「名震一方第六百六十二章」这类粘连的分卷名还原。"""
    if not name:
        return None
    cleaned = re.sub(rf"第?\s*{NUM_RE}\s*章.*$", "", name).strip()
    for known in sorted(VOLUME_CANON, key=len, reverse=True):
        if cleaned.startswith(known):
            return VOLUME_CANON[known]
    return None


def clean_title(title: str) -> str:
    title = title.strip()
    title = title.replace("**", "").replace("__", "")
    title = title.strip("_~# \t")

    # 标题里重复章节号：第六百六十二章第六百六十二章闻风而逃
    title = re.sub(rf"^第?\s*{NUM_RE}\s*章\s*", "", title)
    # 去掉行内广告尾巴
    title = AD_SUFFIX.sub("", title)
    # 去掉末尾的祝福语括注
    while TRAILING_GREETING.search(title):
        title = TRAILING_GREETING.sub("", title)
    # 去掉英文/数字噪声，如 d70
    title = ASCII_NOISE.sub("", title)
    # 标题里偶见的引导性逗号
    title = title.strip("，,、：: ")
    return title.strip()


def parse_heading(line: str) -> Heading | None:
    text = line.strip()
    text = AD_SUFFIX.sub("", text)
    text = text.strip()
    if not text or len(text) > 46:
        return None
    if "章" not in text:
        return None
    if NOTE_KEYWORDS.search(text):
        return None

    # 用「最后一个章节标记」定位标题，避免分卷名里的数字干扰
    markers = list(CHAPTER_MARKER.finditer(text))
    if not markers:
        return None
    marker = markers[-1]
    number = cn_to_int(marker.group(1))
    if not (0 < number < 5000):
        return None

    prefix = text[: marker.start()].strip()
    title = clean_title(text[marker.end() :])
    if len(title) > 28:
        return None
    if BAD_TITLE_PUNCT.search(title):
        return None
    if "章" in title:
        return None

    volume = ""
    warnings: list[str] = []
    if prefix:
        chapter_label = CHAPTER_MARKER.fullmatch(prefix)
        volume_match = VOLUME_PREFIX.match(prefix)
        if chapter_label:
            warnings.append("标题重复编号")
        elif volume_match:
            volume_num = cn_to_int(volume_match.group(1))
            volume_name = volume_match.group(2).strip()
            canon = canon_volume_name(volume_name)
            if canon is None:
                canon = re.sub(rf"第?\s*{NUM_RE}\s*章.*$", "", volume_name).strip()
                if canon:
                    warnings.append("未知分卷名")
            else:
                volume_name = canon
            volume = f"第{volume_num}卷 {volume_name}".strip() if volume_name else f"第{volume_num}卷"
        else:
            return None

    return Heading(pos=0, raw=text, num=number, title=title, volume=volume, warnings=warnings)


def parse_headings(lines: list[str]) -> list[Heading]:
    """提取全部标题，并合并紧邻的重复标题行。"""
    headings: list[Heading] = []
    for index, line in enumerate(lines):
        heading = parse_heading(line)
        if heading is None:
            continue
        heading.pos = index
        if headings and heading.num == headings[-1].num and index - headings[-1].pos <= 2:
            # 同一章的标题重复出现（常见于「第X卷…第N章」+「第N章」两行）
            previous = headings[-1]
            if heading.volume and not previous.volume:
                previous.volume = heading.volume
            if len(heading.title) > len(previous.title):
                previous.title = heading.title
            previous.pos = index
            previous.raw += " || " + heading.raw
            previous.warnings.append("重复标题已合并")
            continue
        headings.append(heading)
    return headings
