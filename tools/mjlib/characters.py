"""人物索引：统计词表中人物在各章的出现、首末登场与同场关系。

「待考人物」一节只收原文用「名叫/叫做/自称……」句式明确给出、词表里又没有的名字。
抽取时按引号与虚词切断，避免把「名叫许火的老者」切成「许火的老」这类半截词；
单章龙套（只在 1 章露脸）不列，见 ``MIN_CHAPTERS``。
"""

from __future__ import annotations

import collections
import json
import re

from .arcs import ARC_LABEL, ARC_ORDER, ARC_RANGE, arc_of
from .textio import BIO_DIR, CANON_DIR, DOCS, INDEX_DIR, read_json, write_json

GLOSSARY = DOCS / "glossary" / "characters.json"
NON_PERSON_TERMS = DOCS / "glossary" / "non_person_terms.json"

# 「名叫X」「自称X」这类句式。`本名` 单独用会大量命中「本命法宝」，另收 `本名叫/本名为`；
# `什么叫做` 是设问，不是起名，用后顾断言排掉。
INTRO_KEYWORDS = r"名叫|(?<!什)(?<!么)叫做|唤作|自称|本名叫|本名为|绰号"

# 有引号：名字被引号夹住，边界可靠。
QUOTED_NAME = re.compile(rf"(?:{INTRO_KEYWORDS})\s*[“\"]([^”\"\n]{{1,12}})[”\"]")
# 无引号：先吞 2–6 个汉字，再按虚词切。
BARE_NAME = re.compile(rf"(?:{INTRO_KEYWORDS})([\u4e00-\u9fa5]{{2,6}})")

# 名字里不会有这些虚词：从左往右遇到第一个（且已够 2 字）就切断。
RIGHT_BOUNDARY = set(
    "的了着过们是在和与也都就这那有不被把上下之而其此一个位名条只让向先才再已及"
    "呢吧啊哦很更最又还便即于从对将并或如地"
)
# 名字开头的虚词/代词，属于句式而非姓名。
LEFT_TRIM = set("的是他她它我你这那一位名个有也就都且并便即还又更最")

STOP_NAMES = {
    "什么",
    "怎么",
    "自己",
    "对方",
    "此人",
    "那人",
    "众人",
    "大家",
    "道友",
    "前辈",
    "晚辈",
    "老夫",
    "在下",
}

# 名字后面紧跟这些字符时，说明名字到边界了。
ACCEPT_AFTER = set(
    "的了是也就却便即而并在和与都对把被这那之有所为个位名"
    "，。！？“”\"'\n…；：、·—（）《》 　"
)

# 「名叫X的……」「名叫X地……」里，中心词得是人。前缀收常见的容貌、装束、年岁描写。
PERSON_HEADS = re.compile(
    r"^(?:蒙面|翠衫|蓝衫|白衫|宫装|黑袍|白袍|青袍|黄袍|灰袍|绿袍|紫袍|金袍|银袍|红袍|"
    r"黑衣|白衣|彩衣|银发|白发|黄发|紫发|圆脸|娇媚|枯瘦|肥胖|驼背|年迈|年轻|中年|青年|"
    r"上古|银阶|金阶|玉阶|面带|头生)?"
    r"(?:老者|老人|老翁|老汉|大汉|壮汉|巨汉|黑汉|汉子|妇人|少妇|少女|女童|男童|"
    r"男子|女子|中年人|儒生|修士|童子|丫头|侍女|僧人|道士|道人|骑士|弟子|长老|"
    r"真人|仙子|存在|散修|炼体士|首领|头目|胖子|魔鹰|魔尊|魔人|魔族|异族|族人|"
    r"妖兽|魔兽|古兽|灵族|老魔|老怪|道友|前辈|师弟|师兄|同门|上人|圣女|圣祖|"
    r"大乘|小厮|护卫|侍从|掌柜|店主|商人|官员|将军|士兵|人)"
)

# 中心词是这些东西时，说明抓到的不是人名（功法、器物、地名、组织）。
NON_PERSON_HEADS = re.compile(
    r"^(?:东西|材料|组织|地方|丹方|灵丹|灵液|灵药|功法|秘术|法决|法诀|神通|术|阵|"
    r"符篆|大阵|乐器|宝物|法器|灵宝|傀儡|飞虫|妖虫|奇虫|山岭|山脉|城池|大城|小城|"
    r"岛屿|大部|州郡|部落|偏院|建筑|场所|魂石|修仙界|意义|行为|事迹|规矩|好处|"
    r"道理|势力|族群|分支)"
)

# 「偶尔出现」的门槛：只在 1 章出现、或字面命中不足 3 次的名字不列。
MIN_CHAPTERS = 2
MIN_HITS = 3
MAX_CANDIDATES = 60


def load_characters() -> list[dict]:
    payload = read_json(GLOSSARY)
    return payload["characters"]


def _alias_list(entry: dict) -> list[str]:
    name = entry["name"]
    aliases = []
    for alias in entry.get("aliases", []):
        if alias and alias not in name and name not in alias:
            aliases.append(alias)
    return aliases


def scan_characters() -> tuple[dict, dict]:
    characters = load_characters()
    lookup: list[tuple[str, str]] = []
    for entry in characters:
        lookup.append((entry["name"], entry["name"]))
        for alias in _alias_list(entry):
            lookup.append((alias, entry["name"]))

    stats: dict[str, dict] = {
        entry["name"]: {
            "name": entry["name"],
            "arc": arc_of(entry),
            "cross": bool(entry.get("cross")),
            "tags": entry.get("tags", []),
            "note": entry.get("note", ""),
            "count": 0,
            "chapters": {},
            "first_seq": None,
            "last_seq": None,
        }
        for entry in characters
    }
    pair_counts: collections.Counter = collections.Counter()

    with (CANON_DIR / "novel.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            chapter = json.loads(line)
            text = "\n".join(chapter["paragraphs"])
            present = {}
            for surface, canonical in lookup:
                hits = text.count(surface)
                if not hits:
                    continue
                present[canonical] = present.get(canonical, 0) + hits
            for canonical, hits in present.items():
                row = stats[canonical]
                row["count"] += hits
                row["chapters"][str(chapter["seq"])] = hits
                if row["first_seq"] is None:
                    row["first_seq"] = chapter["seq"]
                row["last_seq"] = chapter["seq"]
            names = sorted(present)
            for index, left in enumerate(names):
                for right in names[index + 1 :]:
                    pair_counts[(left, right)] += 1

    companions: dict[str, list[dict]] = {name: [] for name in stats}
    for (left, right), count in pair_counts.items():
        companions[left].append({"name": right, "chapters": count})
        companions[right].append({"name": left, "chapters": count})
    for name, rows in companions.items():
        rows.sort(key=lambda item: -item["chapters"])
        stats[name]["companions"] = rows[:6]

    candidates = collect_candidates(stats)
    return stats, {"candidates": candidates}


def collect_candidates(stats: dict) -> list[dict]:
    """原文点名却没进词表的名字。

    只看「名叫/叫做/唤作/自称/本名叫/绰号」这类起名句式；单章龙套与非人名用词
    一并过滤，剩下的才值得人工判断要不要入词表。
    """
    known = known_names(stats)
    excluded = non_person_terms()
    found: collections.Counter = collections.Counter()
    contexts: dict[str, str] = {}

    with (CANON_DIR / "novel.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            chapter = json.loads(line)
            for paragraph in chapter["paragraphs"]:
                for name, start, end in iter_introduced_names(paragraph):
                    if not accept_candidate(name, paragraph, end, known, excluded):
                        continue
                    found[name] += 1
                    if name not in contexts:
                        contexts[name] = sample_context(paragraph, start)

    totals = name_occurrences(list(found), known)
    rows = []
    for name in found:
        total, chapters = totals.get(name, (0, 0))
        if total < MIN_HITS or chapters < MIN_CHAPTERS:
            continue
        rows.append(
            {
                "name": name,
                "count": total,
                "chapters": chapters,
                "sample": contexts[name],
            }
        )
    rows.sort(key=lambda item: (-item["chapters"], -item["count"], item["name"]))
    return rows[:MAX_CANDIDATES]


def known_names(stats: dict) -> set[str]:
    """词表里的正名与别名，加上统计里出现过的名字。"""
    known = set(stats)
    for entry in load_characters():
        known.add(entry["name"])
        known.update(entry.get("aliases", []))
    return known


def non_person_terms() -> set[str]:
    """人工维护的非人名清单（功法、器物、地名、组织、称谓）。"""
    if not NON_PERSON_TERMS.exists():
        return set()
    payload = read_json(NON_PERSON_TERMS)
    return {item["name"] for item in payload.get("terms", [])}


def iter_introduced_names(paragraph: str):
    """逐处产出（名字，起始位置，结束位置）。"""
    for match in QUOTED_NAME.finditer(paragraph):
        name = match.group(1).strip()
        if name:
            yield name, match.start(1), match.end()
    for match in BARE_NAME.finditer(paragraph):
        name = trim_name(match.group(1))
        if name:
            yield name, match.start(1), match.start(1) + len(name)


def trim_name(raw: str) -> str:
    """在第一个虚词处切断，得到真正的名字。

    「名叫许火的老者」→「许火」；「名叫南宫婉的女修」→「南宫婉」。切断后多出来的
    已知名（如「南宫婉堂」）留给 ``is_known_collision`` 处理。
    """
    name = raw
    for index, char in enumerate(name):
        if index >= 2 and char in RIGHT_BOUNDARY:
            name = name[:index]
            break
    while name and name[0] in LEFT_TRIM:
        name = name[1:]
    return name if 2 <= len(name) <= 6 else ""


def is_known_collision(name: str, known: set[str]) -> bool:
    """候选与词表重名，或是词表名字的一部分（如「金光」之于「金光上人」）。"""
    if name in known:
        return True
    if any(other.startswith(name) for other in known if len(other) > len(name)):
        return True
    return any(name[:index] in known for index in range(2, len(name)))


def followed_by_person(paragraph: str, end: int) -> bool:
    """名字之后是不是「的＋人」或直接接人称词。"""
    if paragraph[end : end + 1] in "”\"":
        end += 1
    rest = paragraph[end : end + 8]
    if not rest:
        return False
    # 名字后面接动词时态词，说明抓到的是「自称修炼了」这类动词短语。
    if rest[0] in "了着过":
        return False
    if rest[0] in ACCEPT_AFTER:
        if rest[0] not in "的地":
            return True
        head = rest[1:11]
        if NON_PERSON_HEADS.match(head):
            return False
        return bool(PERSON_HEADS.match(head))
    return bool(PERSON_HEADS.match(rest))


def accept_candidate(
    name: str, paragraph: str, end: int, known: set[str], excluded: set[str]
) -> bool:
    return (
        2 <= len(name) <= 6
        and name not in STOP_NAMES
        and name not in excluded
        and not is_known_collision(name, known)
        and followed_by_person(paragraph, end)
    )


def sample_context(paragraph: str, start: int, width: int = 46) -> str:
    left = max(0, start - 18)
    text = paragraph[left : start + width].replace("\n", " ")
    return ("…" if left else "") + text


def name_occurrences(names: list[str], known: set[str]) -> dict[str, tuple[int, int]]:
    """全文字面命中次数与出现章数；被更长的已知名字覆盖的命中不计。"""
    long_known = [item for item in known if len(item) >= 3]
    wrappers = {
        name: [item for item in long_known if name in item and item != name]
        for name in names
    }
    result = {name: (0, 0) for name in names}
    with (CANON_DIR / "novel.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            chapter = json.loads(line)
            text = "\n".join(chapter["paragraphs"])
            for name in names:
                total, chapters = result[name]
                hits = count_standalone(text, name, wrappers[name])
                if hits:
                    result[name] = (total + hits, chapters + 1)
    return result


def count_standalone(text: str, name: str, wrappers: list[str]) -> int:
    """数 name 的独立出现，跳过被更长已知名包含的位置（如「果儿」之于「白果儿」）。"""
    count = 0
    start = 0
    while True:
        pos = text.find(name, start)
        if pos < 0:
            return count
        covered = False
        for other in wrappers:
            offset = other.find(name)
            while offset >= 0:
                begin = pos - offset
                if begin >= 0 and text[begin : begin + len(other)] == other:
                    covered = True
                    break
                offset = other.find(name, offset + 1)
            if covered:
                break
        if not covered:
            count += 1
        start = pos + 1


def _seq(value) -> str:
    return "—" if value is None else str(value)


def render_markdown(stats: dict, extra: dict) -> str:
    rows = sorted(
        stats.values(),
        key=lambda row: (ARC_ORDER.index(row.get("arc", "人界")), -row["count"], row["name"]),
    )
    total = sum(row["count"] for row in rows)
    by_arc = {
        arc: [row for row in rows if row.get("arc", "人界") == arc] for arc in ARC_ORDER
    }
    lines = [
        "# 人物索引（自动统计）",
        "",
        "> 由 `python3 tools/mj.py characters` 生成。统计的是原文出现的字面次数，"
        "包含叙述与对白，不等同于「出场章数」。别名只收不影响歧义的写法。",
        "> 人物按词表 `arc` 归入人界篇或灵界篇；跨篇人物只在主篇列一次，标“跨篇”。",
        "",
        f"- 词表人物：{len(rows)}",
        f"- 命中总次数：{total:,}",
        f"- 人界篇：{len(by_arc['人界'])} 人",
        f"- 灵界篇：{len(by_arc['灵界'])} 人",
        "",
    ]
    for arc in ARC_ORDER:
        lines.extend(
            [
                f"## {ARC_LABEL[arc]}（{ARC_RANGE[arc]}）",
                "",
                "| 人物 | 标签 | 出现次数 | 首现章 | 末现章 | 高频同场人物 |",
                "|---|---|---|---|---|---|",
            ]
        )
        if not by_arc[arc]:
            lines.append("| — | — | 0 | — | — | — |")
        for row in by_arc[arc]:
            tags = "、".join(row["tags"]) or "—"
            companions = "、".join(
                f"{item['name']}({item['chapters']})"
                for item in row.get("companions", [])[:4]
            )
            suffix = "（跨篇）" if row.get("cross") else ""
            link = f"[{row['name']}](./{ARC_LABEL[arc]}/{row['name']}/人物志.md){suffix}"
            lines.append(
                f"| {link} | {tags} | {row['count']:,} | {_seq(row['first_seq'])} | "
                f"{_seq(row['last_seq'])} | {companions or '—'} |"
            )
        lines.append("")

    lines.extend(
        [
            "## 待考人物（原文点名、未入词表）",
            "",
            "> 只收原文用「名叫/叫做/唤作/自称/本名叫/绰号」句式点过名、且跨 "
            f"{MIN_CHAPTERS} 章以上、字面命中 ≥{MIN_HITS} 次的名字。单章露一面的龙套不列；"
            "功法、器物、地名、组织记在 `docs/glossary/non_person_terms.json`。"
            "名字按虚词切断，引号内的名字按引号截取。",
            "",
        ]
    )
    candidates = extra.get("candidates", [])
    if candidates:
        lines.append("| 名字 | 出现章数 | 字面命中 | 示例上下文 |")
        lines.append("|---|---|---|---|")
        for item in candidates:
            lines.append(
                f"| {item['name']} | {item['chapters']} | {item['count']} | {item['sample']} |"
            )
    else:
        lines.append("无。")
    lines.append("")
    return "\n".join(lines)


def run() -> dict:
    stats, extra = scan_characters()
    write_json(INDEX_DIR / "characters.json", {"stats": stats, "extra": extra})
    report = render_markdown(stats, extra)
    BIO_DIR.mkdir(parents=True, exist_ok=True)
    (BIO_DIR / "人物索引.md").write_text(report, encoding="utf-8")
    counts = {arc: sum(1 for row in stats.values() if row.get("arc") == arc) for arc in ARC_ORDER}
    print(f"人物索引: {BIO_DIR / '人物索引.md'}")
    print(
        f"词表人物: {len(stats)}（人界篇 {counts['人界']} / 灵界篇 {counts['灵界']}），"
        f"待考候选: {len(extra['candidates'])}"
    )
    return stats


def timeline(name: str) -> None:
    payload = read_json(INDEX_DIR / "characters.json")
    entries = load_characters()
    entry = next((item for item in entries if item["name"] == name), None)
    if entry is None:
        entry = next(
            (item for item in entries if name in item.get("aliases", [])), None
        )
    if entry is not None and entry["name"] != name:
        print(f"提示：「{name}」是「{entry['name']}」的别名，按正名显示。")
        name = entry["name"]
    stats = payload["stats"].get(name)
    if not stats:
        raise SystemExit(f"词表中没有「{name}」")
    entry = entry or {}
    arc = stats.get("arc") or arc_of(entry)
    cross = stats.get("cross", bool(entry.get("cross")))
    chapters = stats["chapters"]
    print(
        f"{name}：{ARC_LABEL[arc]}，出现 {stats['count']} 次，{len(chapters)} 章"
        + ("（跨篇）" if cross else "")
    )
    previous = None
    for seq_text in sorted(chapters, key=int):
        seq = int(seq_text)
        if previous is not None and seq - previous <= 8:
            print(f"  … {seq} (+{seq - previous})  {chapters[seq_text]} 次")
        else:
            print(f"  第{seq}章  {chapters[seq_text]} 次")
        previous = seq
