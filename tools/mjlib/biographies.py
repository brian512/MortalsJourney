"""为每个人物建立独立目录：素材、小说、人物志骨架。

目录按原著叙事阶段分两篇：

    列传/人界篇/<人物>/
    列传/灵界篇/<人物>/

人物归属看 ``docs/glossary/characters.json`` 的 ``arc`` 字段；跨篇人物用
``cross: true`` 标注，目录只放主篇一处。
"""

from __future__ import annotations

from pathlib import Path

from .arcs import ARC_DESC, ARC_END, ARC_LABEL, ARC_ORDER, ARC_RANGE, ARC_START, arc_of
from .textio import BIO_DIR, DOCS, INDEX_DIR, read_json

MATERIAL_README = """# 素材

存放这个人物的考据与写作素材：

- `人物资料.md`：群像式总档（定位、基本信息、关系网、时间线、台词选、写作边界）
- `时间线.md`：按章号整理的关键节点
- `摘录.md`：原文摘录（标注 seq）
- `设定.md`：境界、法宝、关系、地理
- `检索记录/`：`mj search`、`mj timeline` 的输出

原则：每条素材都标原文 seq；检索不到就写“待考”。
跨篇人物要在条目上标 `[人界]` 或 `[灵界]`，避免两篇节点混在一起。
"""

NOVEL_README = """# 小说

存放这个人物的成品：

- `人物志.md` 的完整版（也可以直接写在上层 `人物志.md`）
- 列传、番外、多视角成长线
- 命名建议：`001-少年篇.md`、`002-黄枫谷.md`

写作规则见 `.cursor/rules/20-prose.mdc`、`.cursor/rules/30-character.mdc`。
"""


def _write_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.write_text(content, encoding="utf-8")


def _is_untouched_skeleton(text: str) -> bool:
    """判断人物志是否仍是 `mj bio` 生成的空骨架。"""
    return (
        "骨架由 `python3 tools/mj.py bio` 生成" in text
        and "（待写：这个人是谁，为什么重要。）" in text
    )


def _write_skeleton(path: Path, content: str) -> None:
    """新目录写骨架；旧版空骨架升级；已有正文则不动。"""
    if not path.exists():
        path.write_text(content, encoding="utf-8")
        return
    if _is_untouched_skeleton(path.read_text(encoding="utf-8")):
        path.write_text(content, encoding="utf-8")


def arc_dir(arc: str) -> Path:
    """返回某一篇的根目录，例如 列传/人界篇。"""
    return BIO_DIR / ARC_LABEL[arc_of({"arc": arc})]


def character_dir(name: str, entry: dict) -> Path:
    """返回某个人物的目录，例如 列传/灵界篇/银月。"""
    return arc_dir(arc_of(entry)) / name


def _stat_lines(stats: dict | None) -> list[str]:
    if not stats:
        return ["- 出现次数：待统计（先运行 `python3 tools/mj.py characters`）"]
    companions = "、".join(
        f"{item['name']}({item['chapters']})" for item in stats.get("companions", [])[:5]
    )
    return [
        f"- 出现次数：{stats['count']:,}",
        f"- 首现 / 末现：第 {stats['first_seq']} 章 / 第 {stats['last_seq']} 章",
        f"- 高频同场：{companions or '—'}",
    ]


def render_skeleton(entry: dict, stats: dict | None) -> str:
    name = entry["name"]
    arc = arc_of(entry)
    tags = "、".join(entry.get("tags", [])) or "—"
    aliases = "、".join(entry.get("aliases", [])) or "—"
    cross = "是" if entry.get("cross") else "否"
    note = entry.get("note", "").strip()
    note_line = f"- 备注：{note}\n" if note else ""
    stat_lines = _stat_lines(stats)
    return f"""# {name}

> 骨架由 `python3 tools/mj.py bio` 生成。可以直接在这里写人物志，也可以把成稿放 `小说/`。

- 篇：{ARC_LABEL[arc]}（{ARC_RANGE[arc]}）
- 跨篇：{cross}（跨篇人物只在主篇建目录，另一篇的节点在素材里标 `[人界]` / `[灵界]`）
- 标签：{tags}
- 别名：{aliases}
{note_line}{chr(10).join(stat_lines)}

## 一句话

（待写：这个人是谁，为什么重要。）

## 成长线

| 阶段 | 章号 | 身份/境界 | 关键选择 | 代价 | 变化 |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

## 关系

- 师门/传承：
- 道侣/红颜：
- 盟友/对手：

## 关键节点

| 章 | 事件 | 原文依据 |
|---|---|---|
|  |  |  |

## 素材与产出

- 素材：`素材/`（时间线、摘录、设定、检索记录）
- 小说：`小说/`（列传、番外、多视角成长线）

## 待考

- 
"""


def _ensure_character_dir(name: str, entry: dict, stats: dict | None) -> Path:
    directory = character_dir(name, entry)
    (directory / "素材").mkdir(parents=True, exist_ok=True)
    (directory / "小说").mkdir(parents=True, exist_ok=True)
    _write_skeleton(directory / "人物志.md", render_skeleton(entry, stats))
    _write_if_missing(directory / "素材" / "README.md", MATERIAL_README)
    _write_if_missing(directory / "小说" / "README.md", NOVEL_README)
    return directory


def _load_sources() -> tuple[list[dict], dict[str, dict]]:
    entries = read_json(DOCS / "glossary" / "characters.json")["characters"]
    stats_path = INDEX_DIR / "characters.json"
    stats_payload = read_json(stats_path) if stats_path.exists() else {}
    return entries, stats_payload.get("stats", {})


def _lookup(entries: list[dict], name: str) -> tuple[dict | None, str]:
    """按人物名或别名查词表；别名返回正名。"""
    for entry in entries:
        if entry["name"] == name:
            return entry, name
    for entry in entries:
        if name in entry.get("aliases", []):
            return entry, entry["name"]
    return None, name


def ensure_character(name: str) -> Path:
    entries, stats = _load_sources()
    entry, canonical = _lookup(entries, name)
    if entry is None:
        entry = {"name": name, "aliases": [], "tags": [], "arc": "人界"}
        print(f"提示：词表里没有「{name}」，先按人界篇建骨架；请补 docs/glossary/characters.json。")
    elif canonical != name:
        print(f"提示：「{name}」是「{canonical}」的别名，按「{canonical}」处理。")
    return _ensure_character_dir(canonical, entry, stats.get(canonical))


def _row(entry: dict, stats: dict | None) -> dict:
    stats = stats or {}
    return {
        "name": entry["name"],
        "arc": arc_of(entry),
        "cross": bool(entry.get("cross")),
        "tags": entry.get("tags", []),
        "count": stats.get("count", 0),
        "first_seq": stats.get("first_seq", "—"),
        "last_seq": stats.get("last_seq", "—"),
    }


def _arc_rows(entries: list[dict], stats: dict[str, dict], arc: str) -> list[dict]:
    rows = [_row(entry, stats.get(entry["name"])) for entry in entries if arc_of(entry) == arc]
    rows.sort(key=lambda row: (-row["count"], row["name"]))
    return rows


def _volumes_for(arc: str) -> list[dict]:
    index_path = INDEX_DIR / "index.json"
    if not index_path.exists():
        return []
    volumes = read_json(index_path).get("volumes", [])
    low, high = ARC_START[arc], ARC_END[arc]
    return [
        volume
        for volume in volumes
        if volume["start_seq"] <= high and volume["end_seq"] >= low
    ]


def _volume_table(arc: str) -> list[str]:
    volumes = _volumes_for(arc)
    if not volumes:
        return []
    lines = [
        "## 分卷",
        "",
        "| 分卷 | 起止章 | 章数 |",
        "|---|---|---|",
    ]
    for volume in volumes:
        lines.append(
            f"| {volume['volume']} | {volume['start_seq']}–{volume['end_seq']} | "
            f"{volume['chapters']} |"
        )
    lines.append("")
    return lines


HUMAN_BEATS = """## 篇内节点

| 段落 | 章界 | 备注 |
|---|---|---|
| 七玄门 / 凡人 | 1–99 | 韩立入道，墨大夫、厉飞雨、张铁 |
| 黄枫谷 / 天南 | 100–363 | 血色试炼、魔道入侵 |
| 乱星海 | 364–595 | 天星城、虚天殿；动画“红尘劫”（据公开资料为第 85–87 集）对应第 412 章前后，何仙师在此段登场 |
| 天南 / 大晋 | 596–1263 | 落云宗、坠魔谷、昆吾山、化神 |

> 乱星海段（364–595）多势力交织，另有群像总入口：
> [乱星海人物群像.md](./乱星海人物群像.md)（地理、势力、分层清单、写作红线）。
"""

SPIRIT_BEATS = """## 篇内节点

| 段落 | 章界 | 备注 |
|---|---|---|
| 初入灵界 | 1264–1354 | 飞升灵界，入天渊城 |
| 灵界百族 | 1355–1749 | 天云十三族、广寒界、地渊 |
| 魔界之战 | 1750–2164 | 魔界、螟虫之母、圣岛 |
| 真仙降世 | 2165–2439 | 马良降世、大乘之战、飞升 |
"""


def bio_progress(arc: str, rows: list[dict]) -> str:
    """统计该篇人物志的成稿情况：已成稿 / 仍为骨架。"""
    written = skeleton = 0
    for row in rows:
        path = arc_dir(arc) / row["name"] / "人物志.md"
        if not path.exists():
            continue
        if _is_untouched_skeleton(path.read_text(encoding="utf-8")):
            skeleton += 1
        else:
            written += 1
    total = written + skeleton
    if total == 0:
        return "- 人物志：尚无目录（先运行 `python3 tools/mj.py bio`）"
    if skeleton == 0:
        return f"- 人物志：{written}/{total} 已成稿，无骨架残留"
    return f"- 人物志：已成稿 {written} 篇，仍为骨架 {skeleton} 篇"


def render_arc_readme(arc: str, entries: list[dict], stats: dict[str, dict]) -> str:
    rows = _arc_rows(entries, stats, arc)
    cross_count = sum(1 for row in rows if row["cross"])
    lines = [
        f"# {ARC_LABEL[arc]}",
        "",
        f"> {ARC_RANGE[arc]}。{ARC_DESC[arc]}",
        "",
        f"- 人物：{len(rows)} 人，其中跨篇 {cross_count} 人",
        f"- 目录：`列传/{ARC_LABEL[arc]}/<人物>/`",
        "- 跨篇人物只在主篇建目录，另一篇以“跨篇”标注，避免维护两份。",
        bio_progress(arc, rows),
        "",
    ]
    lines.extend(_volume_table(arc))
    lines.extend((HUMAN_BEATS if arc == "人界" else SPIRIT_BEATS).splitlines())
    lines.extend(
        [
            "",
            "## 人物",
            "",
            "| 人物 | 标签 | 出现次数 | 首现 | 末现 | 跨篇 |",
            "|---|---|---|---|---|---|",
        ]
    )
    for row in rows:
        tags = "、".join(row["tags"]) or "—"
        cross = "跨篇" if row["cross"] else ""
        lines.append(
            f"| [{row['name']}](./{row['name']}/人物志.md) | {tags} | {row['count']:,} | "
            f"{row['first_seq']} | {row['last_seq']} | {cross} |"
        )
    lines.extend(
        [
            "",
            "体例与考据规则见 `docs/04-人物列传.md`、`.cursor/skills/character-codex`。",
            "",
        ]
    )
    return "\n".join(lines)


def _top_table(arc: str, entries: list[dict], stats: dict[str, dict], limit: int = 10) -> list[str]:
    rows = _arc_rows(entries, stats, arc)[:limit]
    if not rows:
        return []
    lines = [
        f"### {ARC_LABEL[arc]}前 {len(rows)} 人",
        "",
        "| 人物 | 标签 | 出现次数 | 首现 | 末现 |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        tags = "、".join(row["tags"]) or "—"
        suffix = "（跨篇）" if row["cross"] else ""
        lines.append(
            f"| [{row['name']}](./{ARC_LABEL[arc]}/{row['name']}/人物志.md){suffix} | {tags} | "
            f"{row['count']:,} | {row['first_seq']} | {row['last_seq']} |"
        )
    lines.append("")
    return lines


def render_readme(entries: list[dict], stats: dict[str, dict]) -> str:
    human = _arc_rows(entries, stats, "人界")
    spirit = _arc_rows(entries, stats, "灵界")
    human_cross = sum(1 for row in human if row["cross"])
    spirit_cross = sum(1 for row in spirit if row["cross"])
    lines = [
        "# 列传",
        "",
        "按原著叙事阶段分两篇：",
        "",
        "| 篇目 | 章界 | 人数 | 跨篇 |",
        "|---|---|---|---|",
        f"| 人界篇 | {ARC_RANGE['人界']} | {len(human)} | {human_cross} |",
        f"| 灵界篇 | {ARC_RANGE['灵界']} | {len(spirit)} | {spirit_cross} |",
        "",
        "每个人物一个目录：",
        "",
        "```",
        "列传/",
        "  README.md",
        "  人物索引.md",
        "  人界篇/",
        "    README.md",
        "    <人物>/",
        "      人物志.md      # 人物小传/主线，可直接续写",
        "      素材/          # 时间线、摘录、设定、检索记录",
        "      小说/          # 列传、番外、多视角成长线",
        "  灵界篇/",
        "    README.md",
        "    <人物>/ …",
        "```",
        "",
        "新增人物：",
        "",
        "```bash",
        "python3 tools/mj.py bio --name <人物名>",
        "```",
        "",
        "词表在 `docs/glossary/characters.json`：`arc` 填 `人界` 或 `灵界`；",
        "故事跨两篇的加 `\"cross\": true`，目录仍只放主篇一处。",
        "",
        "## 分篇规则",
        "",
        f"- 人界篇：{ARC_RANGE['人界']}；灵界篇：{ARC_RANGE['灵界']}。",
        "- 归属看人物的主要活动阶段，不只看首次登场；例：银月首现于第 614 章（人界），主篇归灵界。",
        "- 跨篇人物只在主篇建目录，另一篇的节点在素材里标 `[人界]` / `[灵界]`。",
        "- 同音/同形词会污染字面统计（如“金青两色”“六足”“云淡风轻”），引用次数前先回查上下文。",
        "",
        "## 待补",
        "",
        "- 仍有少量低戏份人名未单独立目：凡人帮派的沈重山、黑熊、沈三、毒秀才，"
        "燕家堡的燕柱，灵石矿的余兴等。新增时先入词表并补 `arc`。",
        "- 同名/同形词条目（金青、六足、魔光、涅槃）在索引里次数偏高，"
        "写作前先看 `素材/` 与上下文。",
        "",
        "## 人物索引",
        "",
        "完整统计见 [人物索引.md](./人物索引.md)。各篇前 10 人：",
        "",
    ]
    lines.extend(_top_table("人界", entries, stats))
    lines.extend(_top_table("灵界", entries, stats))
    lines.extend(
        [
            "## 写作顺序",
            "",
            "1. 韩立（定调）",
            "2. 墨大夫（反派/师者）",
            "3. 厉飞雨（凡人侧）",
            "4. 南宫婉（道侣线）",
            "5. 银月（妖族/器灵线）",
            "6. 石昆、千秋圣女（灵界百族线）",
            "",
            "体例与考据规则见 `docs/04-人物列传.md`、`.cursor/skills/character-codex`。",
            "",
        ]
    )
    return "\n".join(lines)


def ensure_all(names: list[str] | None = None) -> None:
    BIO_DIR.mkdir(parents=True, exist_ok=True)
    entries, stats = _load_sources()
    selected = entries
    if names:
        wanted = set(names)
        selected = [entry for entry in entries if entry["name"] in wanted]
        missing = wanted - {entry["name"] for entry in entries}
        for name in sorted(missing):
            selected.append({"name": name, "aliases": [], "tags": [], "arc": "人界"})
    for arc in ARC_ORDER:
        arc_dir(arc).mkdir(parents=True, exist_ok=True)
    for entry in selected:
        _ensure_character_dir(entry["name"], entry, stats.get(entry["name"]))
    for arc in ARC_ORDER:
        (arc_dir(arc) / "README.md").write_text(
            render_arc_readme(arc, entries, stats), encoding="utf-8"
        )
    (BIO_DIR / "README.md").write_text(render_readme(entries, stats), encoding="utf-8")
    counts = {arc: sum(1 for entry in entries if arc_of(entry) == arc) for arc in ARC_ORDER}
    print(
        f"人物目录: {BIO_DIR}（人界篇 {counts['人界']} 人 / 灵界篇 {counts['灵界']} 人，"
        f"本次处理 {len(selected)} 人）"
    )
