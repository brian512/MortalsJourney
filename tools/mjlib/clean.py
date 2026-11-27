"""广告、作者感言与乱码字符的清洗规则。

语料来自多个手打/盗版站点拼接，广告既出现在独立段落，也插在句子中间，
还有用拼音、HTML 实体、装饰符号替换汉字的情况。这里的规则只做「高置信」
清洗：能安全删的删掉，拿不准的原样保留，交给审计与人工复核。
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

# 明确不是正文的字符（OCR/替换产生的填充字）
NOISE_CHARS = set("龘垩冇圞洌丶丨丿丅丄亐囧囦圌仒仐丯灬吖囗鄽囘丵韕胤")

# 站点水印、广告片段，出现在任何位置都删除
SITE_WATERMARKS = [
    r"请看小说网",
    r"奇qisuu书com网",
    r"奇书网",
    r"飞库手机站",
    r"点墨中文网",
    r"中文书库",
    r"泡书吧",
    r"16977小游戏",
    r"hao123\.se",
    r"冠军贴吧",
    r"一六开",
    r"十六开",
    r"半梦手打",
    r"手机小说站",
    r"电脑小说站",
    r"手机阅读",
    r"手机访问",
    r"专业提供手机电子",
    r"qidian\.com",
    r"m\.qidian\.com",
    r"qisuu",
    r"keaim",
    r"爬书吧",
    r"最好的电子书下载网站",
    r"奇无弹窗",
    r"圣堂",
    r"书mí群",
    r"更新最快",
    r"更新迅速",
    r"更新超快",
    r"十六开更新快",
    r"看小说就来一六开",
    r"威利斯",
    r"小说网手机问",
    r"小说网手机",
    r"专业提供电子书下载\w*",
    r"书电子书下载\w*",
    r"电子书下载乐园[^\s，。]*",
    r"小说网首发手打",
    r"首发手打",
    r"wＷw\.QiＳuu\.cＯm",
    r"电子书下载功能[^！!。]*",
    r"电子书下载功能",
    r"[ｗwＷW]\s*[ω]\s*[ｗwＷW]\s*奇[^\s，。！？]{0,20}网?",
    r"奇[Qq][ìi]suu[^\s，。！？]{0,20}",
    r"suu書?com",
]

URL_RE = re.compile(r"(?:https?://|www\.)[A-Za-z0-9./?=&_%#\-]+", re.I)
SCRIPT_RE = re.compile(r"<script.*?</script>", re.I | re.S)
HTML_TAG_RE = re.compile(r"<[^>]{0,80}>")

# 括号内出现这些词，整段括注视为广告并删除
AD_WORDS = re.compile(
    r"小说网|小说站|中文网|书吧|飞库|起点|qidian|奇书|qisuu|16977|hao123|"
    r"泡书|点墨|一六开|十六开|半梦|冠军贴|专业提供|手机阅读|手机访问|"
    r"更新最快|更新迅速|超速更新|更新超快|首发|手打|文字更新|更多章节|"
    r"广告|最新章节|txt小说|电子书下载"
)
BRACKET_RE = re.compile(r"[（(【\[［〖「『][^（）()【】\[\]［］〖〗「」『』\n]{0,60}[）)】\]］〗」』]")

# 段落级广告/感言判定
NOTE_KEYWORDS = re.compile(
    r"月票|推荐票|求票|求收藏|打赏|订阅|书友|码字|更新|加更|补更|请假|"
    r"见谅|海涵|抱歉|不好意思|生日|中秋|新年|圣诞|快乐|感谢|谢谢|"
    r"电脑前|熬夜|睡觉|宝宝|年会|书评|群号|QQ|活动|新书|推荐|"
    r"票票|微薄|微博|腾讯|杂志|书友群|单章|月票榜|加更|通告|茶馆|群里|"
    r"补上|双倍|求下"
)

# 句尾连载标记
TAIL_MARKERS = [
    re.compile(r"[（(【\[]?\s*未完待续[^）)】\]]{0,80}[）)】\]]?\s*$"),
    re.compile(r"[（(【\[]?\s*如欲知后事如何[^）)】\]]{0,120}[）)】\]]?\s*$"),
    re.compile(r"[（(【\[]?\s*如果您喜欢这部作品[^）)】\]]{0,160}[）)】\]]?\s*$"),
    re.compile(r"[（(【\[]?\s*欢迎您来起点[^）)】\]]{0,160}[）)】\]]?\s*$"),
    re.compile(r"[（(【\[]?\s*支持作者[^）)】\]]{0,80}[）)】\]]?\s*$"),
    re.compile(r"[（(【\[]?\s*手机用户请到[^）)】\]]{0,80}[）)】\]]?\s*$"),
    re.compile(r"[（(]?\s*起点广告\s*[）)]?\s*$"),
]

# 句尾装饰噪声
TAIL_NOISE = re.compile(
    r"(?:\s*(?:[！!]~+[！!]|RO[！!]~+[！!]|@。|@|C+未完待续|口肯文手打更新|"
    r"閣|！。|。！|口))+$"
)

SENTENCE_AD = re.compile(
    r"(?:推荐(?:一下|：|:)?[^。]{0,40}(?:新书|作品|小说)[^。]{0,40}[。！!]?)"
    r"|(?:更多精彩[^。]{0,40})"
    r"|(?:更多好书[^。]{0,40})"
)


@dataclass
class CleanResult:
    text: str
    removed: list[str] = field(default_factory=list)
    is_note: bool = False
    is_ad: bool = False


def _remove_bracketed_ads(text: str) -> tuple[str, list[str]]:
    removed: list[str] = []

    def repl(match: re.Match) -> str:
        fragment = match.group(0)
        if AD_WORDS.search(fragment):
            removed.append(fragment)
            return ""
        return fragment

    return BRACKET_RE.sub(repl, text), removed


def strip_inline_ads(text: str) -> tuple[str, list[str]]:
    removed: list[str] = []
    original = text

    text = SCRIPT_RE.sub("", text)
    text = HTML_TAG_RE.sub("", text)
    text = html.unescape(html.unescape(text))

    text, bracket_removed = _remove_bracketed_ads(text)
    removed.extend(bracket_removed)

    for pattern in SITE_WATERMARKS:
        if re.search(pattern, text, re.I):
            removed.append(pattern)
            text = re.sub(pattern, "", text, flags=re.I)

    for match in URL_RE.finditer(text):
        removed.append(match.group(0))
    text = URL_RE.sub("", text)

    for pattern in TAIL_MARKERS:
        if pattern.search(text):
            removed.append(pattern.pattern)
            text = pattern.sub("", text)

    if SENTENCE_AD.search(text):
        removed.append("SENTENCE_AD")
        text = SENTENCE_AD.sub("", text)

    text = TAIL_NOISE.sub("", text)
    # 句中/段尾的连载标记：只在括号内或句末删除，避免吃掉正文
    text = re.sub(r"[（(【\[]\s*未完待续[^）)】\]]{0,80}[）)】\]]", "", text)
    text = re.sub(r"(?:未完待续[。.]?)$", "", text)
    text = re.sub(r"≮[^≯]{0,30}≯", "", text)
    # 段尾括注式感言：只删含明确感言词的最后一个括注
    text = re.sub(
        r"[（(][^（）()]{0,120}(?:更新|见谅|停电|抱歉|码字|月票|书友|补上)[^（）()]{0,120}[）)]\s*$",
        "",
        text,
    )
    text = re.sub(r"[（(【\[]\s*[）)】\]]", "", text)
    text = re.sub(r"[ \t]+\]", "", text)

    # 个别站点把常用字替换成拼音，只处理语境唯一的写法
    pinyin_fixes = {
        "sè": "色",
        "yīn": "阴",
        "bō动": "波动",
        "luàn颤": "乱颤",
        "dòng穿": "洞穿",
        "lù出": "露出",
        "nòng明白": "弄明白",
        "jiāo错": "交错",
        "mí群": "迷群",
        "xiǎo时": "小时",
        "黑è": "黑色",
    }
    for wrong, right in pinyin_fixes.items():
        text = text.replace(wrong, right)

    cleaned = "".join(ch for ch in text if ch not in NOISE_CHARS)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()

    if cleaned != original and not removed:
        removed.append("noise-char")
    return cleaned, removed


def classify_removed(paragraph: str) -> CleanResult:
    """清洗一段，并判断它是不是整段的广告/作者感言。"""
    original = paragraph
    cleaned, removed = strip_inline_ads(paragraph)

    if not cleaned:
        return CleanResult(text="", removed=removed, is_ad=True)

    # 段尾粘连的作者感言：从最后一句开始，删掉命中感言词的句子
    sentences = re.split(r"(?<=[。！？])", cleaned)
    while len(sentences) > 1:
        tail = sentences[-1].strip()
        if (
            tail
            and len(tail) <= 80
            and "“" not in tail
            and NOTE_KEYWORDS.search(tail)
            and re.search(r"求|月票|票票|更新|补上|见谅|抱歉|码字|书友", tail)
        ):
            sentences.pop()
        else:
            break
    cleaned = "".join(sentences).strip()

    note_score = len(NOTE_KEYWORDS.findall(cleaned))
    has_dialogue = "“" in cleaned or "”" in cleaned
    note_head = cleaned.lstrip("（(【[［·\s")
    strong_start = re.match(
        r"^(?:上架|单章求|求月票|求推荐|求收藏|第[一二三四五六七八九十0-9]+更|"
        r"昨日|昨晚|码字|抱歉|不好意思|感谢|谢谢|呵呵|汗|这两天|这几天|今日还有)",
        note_head,
    )
    asks_for_votes = re.search(r"求[^。]{0,12}(?:月票|推荐票|收藏|订阅)", cleaned)

    book_ad = re.search(r"(?:介绍|推荐)[^。]{0,50}新书", cleaned) and note_score >= 1
    if book_ad:
        return CleanResult(text="", removed=removed, is_note=True)

    if (
        (strong_start and len(cleaned) <= 160 and (not has_dialogue or note_score >= 2))
        or (asks_for_votes and len(cleaned) <= 100)
        or (note_score >= 4 and len(cleaned) <= 250)
        or (note_score >= 2 and not has_dialogue and len(cleaned) <= 120)
    ):
        return CleanResult(text="", removed=removed, is_note=True)

    if cleaned.startswith(("（", "(")) and cleaned.endswith(("）", ")")) and note_score >= 1:
        return CleanResult(text="", removed=removed, is_note=True)

    return CleanResult(text=cleaned, removed=removed, is_note=False)
