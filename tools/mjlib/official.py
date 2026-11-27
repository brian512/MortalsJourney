"""官方章节目录的导入、比对与缺章清单。

目录来自起点《凡人修仙传》页面的归档快照（见 data/00_official/README.md）。
起点目录本身有跳号与重号，不能把「末章编号 2446」当成条目数；本模块按
页面上的实际条目统计，并用归档的试读片段判断某章是否真的存在于底本。
"""

from __future__ import annotations

import difflib
import json
from pathlib import Path

from .textio import CANON_DIR, DOCS, OFFICIAL_DIR
from .volumes import load_volumes, normalize_title, volume_label

CATALOG_PATH = OFFICIAL_DIR / "qidian-107580.json"
REPORT_PATH = DOCS / "报告" / "官方目录比对.md"
MISSING_PATH = Path("原著/索引/缺章清单.md")


def load_catalog() -> list[dict]:
    if not CATALOG_PATH.exists():
        raise SystemExit(f"缺少官方目录：{CATALOG_PATH}")
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def story_entries(catalog: list[dict]) -> list[dict]:
    return [item for item in catalog if item.get("is_story")]


def load_canon() -> list[dict]:
    with (CANON_DIR / "novel.jsonl").open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _preview_hits(preview: str, corpus: str, width: int = 12) -> int:
    hits = 0
    for start in range(0, max(1, len(preview) - width), 4):
        if preview[start : start + width] in corpus:
            hits += 1
    return hits


def find_missing(story: list[dict], canon: list[dict]) -> list[dict]:
    corpus = "\n".join("".join(chapter["paragraphs"]) for chapter in canon)
    missing = []
    for item in story:
        preview = item.get("preview") or ""
        if len(preview) < 60:
            continue
        if _preview_hits(preview, corpus) == 0:
            missing.append(item)
    return missing


def find_duplicates(canon: list[dict], threshold: float = 0.90) -> list[dict]:
    duplicates = []
    for left, right in zip(canon, canon[1:]):
        a = "".join(left["paragraphs"])
        b = "".join(right["paragraphs"])
        if not a or not b or not (0.8 <= len(b) / len(a) <= 1.25):
            continue
        ratio = difflib.SequenceMatcher(None, a[:4000], b[:4000], autojunk=False).ratio()
        if ratio >= threshold:
            duplicates.append(
                {
                    "seq": right["seq"],
                    "title": right["title"],
                    "chars": right["chars"],
                    "duplicate_of_seq": left["seq"],
                    "duplicate_of_title": left["title"],
                    "similarity": round(ratio, 3),
                }
            )
    return duplicates


def _canon_volumes(canon: list[dict]) -> list[dict]:
    result = []
    for chapter in canon:
        volume = chapter.get("volume", "")
        if result and result[-1]["volume"] == volume:
            result[-1]["end_seq"] = chapter["seq"]
            result[-1]["chapters"] += 1
        else:
            result.append(
                {"volume": volume, "start_seq": chapter["seq"], "end_seq": chapter["seq"], "chapters": 1}
            )
    return result


def _volume_rows(canon: list[dict], volumes: list[dict]) -> list[dict]:
    """把官方 11 卷与底本卷界逐卷核对。"""
    ranges = _canon_volumes(canon)
    by_label: dict[str, list[dict]] = {}
    for item in ranges:
        by_label.setdefault(item["volume"], []).append(item)
    by_seq = {chapter["seq"]: chapter for chapter in canon}
    rows = []
    for volume in volumes:
        label = volume_label(volume)
        matched = by_label.get(label, [])
        row = {
            "label": label,
            "official_label": volume["official_label"],
            "official_start_num": volume["official_start_num"],
            "start_title": volume["start_title"],
            "start_seq": None,
            "end_seq": None,
            "chapters": 0,
            "status": "未对齐",
        }
        if len(matched) == 1:
            item = matched[0]
            start = by_seq.get(item["start_seq"])
            row.update(
                {
                    "start_seq": item["start_seq"],
                    "end_seq": item["end_seq"],
                    "chapters": item["chapters"],
                }
            )
            if start and normalize_title(start["title"]) == normalize_title(volume["start_title"]):
                row["status"] = "对齐"
            else:
                row["status"] = "卷首章名不一致"
        elif len(matched) > 1:
            row["status"] = "卷界重复"
        rows.append(row)
    return rows



def compare(write: bool = True) -> dict:
    catalog = load_catalog()
    story = story_entries(catalog)
    canon = load_canon()
    volumes = load_volumes()
    missing = find_missing(story, canon)
    duplicates = find_duplicates(canon)
    empty_titles = [chapter for chapter in canon if not chapter["title"]]
    unlabeled = [chapter for chapter in canon if not chapter.get("volume") or chapter["volume"] == "未标注分卷"]
    volume_rows = _volume_rows(canon, volumes)
    distinct = []
    seen = set()
    for item in story:
        name = (item.get("name") or "").strip()
        if not name:
            continue
        key = (item.get("num"), name)
        if key in seen:
            continue
        seen.add(key)
        distinct.append(item)

    summary = {
        "catalog_entries": len(catalog),
        "story_entries": len(story),
        "distinct_story": len(distinct),
        "canon_chapters": len(canon),
        "missing": len(missing),
        "duplicates": len(duplicates),
        "empty_titles": len(empty_titles),
        "unlabeled_volumes": len(unlabeled),
        "volumes_aligned": sum(1 for row in volume_rows if row["status"] == "对齐"),
    }

    lines = [
        "# 官方目录比对（起点《凡人修仙传》）",
        "",
        "> 由 `python3 tools/mj.py official` 自动生成。",
        f"> 目录快照：`data/00_official/qidian-107580.json`（来源与抓取说明见同目录 README）。",
        "",
        "## 一、口径",
        "",
        f"- 起点目录原始条目：**{len(catalog)}** 条（含作品相关、作者公告、外传）。",
        f"- 其中正文条目：**{len(story)}** 条。作品相关 53 条已排除；作者公告按字数与标题过滤。",
        "- 起点自身的章号有跳号与重号：末章编号是 2446，但实际正文条目不是 2446。",
        "  因此旧文档里的“官方 2,446 章、底本少 12 章”不是可用的数量口径。",
        "",
        "## 二、数量对照",
        "",
        "| 项 | 数量 |",
        "|---|---|",
        f"| 起点正文条目（原始） | {len(story)} |",
        f"| 起点正文条目（去空标题/重号） | {len(distinct)} |",
        f"| 底本 `seq` 章数 | {len(canon)} |",
        f"| 已确认缺失（试读片段在底本中找不到） | {len(missing)} |",
        f"| 底本相邻重复版本 | {len(duplicates)} |",
        f"| 底本空标题章节 | {len(empty_titles)} |",
        "",
        "## 三、已确认缺失的正文",
        "",
        "依据：起点归档页保留每章约 100–150 字的试读；把试读切成 12 字窗口，在底本全文中检索，",
        "全部窗口都命中不到，判为缺失。起点 VIP 正文需订阅，归档只有试读片段。",
        "",
        "| # | 起点章号 | 标题 | 起点字数 | 建议插入位置 |",
        "|---|---|---|---|---|",
    ]
    if not missing:
        lines.append("| — | — | 无缺章 | — | 2026-11-27 已补齐 |")

    # 为每章找插入位置：用官方章号附近的标题在底本中定位
    for index, item in enumerate(missing, start=1):
        anchor = _insert_hint(item, canon)
        lines.append(
            f"| {index} | 第{item['num']}章 | {item['name'] or '（无题）'} | {item['words']} | {anchor} |"
        )

    lines += [
        "",
        "## 四、底本中的相邻重复版本",
        "",
        "这些章与上一章正文相似度 ≥ 0.90，是同一章的两个来源版本；起点目录通常只收一条。",
        "是否删除会改变 `seq`，需先确认下游锚点。",
        "",
        "| 底本 seq | 标题 | 字数 | 与上一章相似度 | 上一章 seq |",
        "|---|---|---|---|---|",
    ]
    if not duplicates:
        lines.append("| — | 无重复版本（2026-11-27 已删除 5 组） | — | — | — |")
    for item in duplicates:
        lines.append(
            f"| {item['seq']} | {item['title'] or '（无题）'} | {item['chars']} | "
            f"{item['similarity']} | {item['duplicate_of_seq']} |"
        )

    lines += [
        "",
        "## 五、标题与分卷",
        "",
        f"- 空标题章节：{len(empty_titles)} 个（`seq`：{', '.join(str(c['seq']) for c in empty_titles)}）。",
        "- 2026-11-27 已修正 4 个空/截断标题：seq 79《拷问》、610《化形之玉与金符玉盒》、",
        "  1113《沉水与玄玉》、1379《血晶摩诃剑》（日志 `corrections/logs/retitle-*.jsonl`）。",
        "- 分卷：起点目录共 11 卷；底本已按官方卷首重新切卷，见第七节。",
        "  源文件第 1–4 卷没有分卷行，第 5–9 卷的分卷行又落在官方卷首之后",
        "  （如源文件把第五卷标在 seq 651，官方卷首《委身之举》在 seq 596），",
        "  因此构建时由 `tools/mjlib/volumes.py` 覆盖源文件分卷，不采用其位置。",
        "- 起点标题与底本标题存在少量异文（如“吸引/诱惑”“吻/香吻销魂”“化形之玉与金符玉盒/化”）。",
        "  这些不一定是错字，可能是不同版本的标题；除非确认，不批量替换。",
        "",
        "## 六、页面分组（起点口径）",
        "",
        "起点把第 3 卷以后合并进 VIP 卷，页面上只有 5 个分组；",
        "第 3–11 卷的卷名要从章节标题前缀里读，标题里的卷名存在“九卷/十卷/十一卷”等残写。",
        "",
        "| 页面分组 | 条目数 | 其中正文 |",
        "|---|---|---|",
    ]
    group_total: dict[str, int] = {}
    group_story: dict[str, int] = {}
    for item in catalog:
        group_total[item["group"]] = group_total.get(item["group"], 0) + 1
        if item.get("is_story"):
            group_story[item["group"]] = group_story.get(item["group"], 0) + 1
    for group, count in group_total.items():
        lines.append(f"| {group} | {count} | {group_story.get(group, 0)} |")

    lines += [
        "",
        "## 七、分卷对齐（起点 11 卷）",
        "",
        "> 卷首以 `data/00_official/volumes.json` 为准；核对项同时检查底本卷首章名。",
        "",
        "| 分卷 | 起点卷首 | 底本起止 seq | 章数 | 核对 |",
        "|---|---|---|---|---|",
    ]
    for row in volume_rows:
        span = f"{row['start_seq']}–{row['end_seq']}" if row["start_seq"] else "—"
        mark = "✓" if row["status"] == "对齐" else f"⚠ {row['status']}"
        lines.append(
            f"| {row['label']} | 第{row['official_start_num']}章《{row['start_title']}》 | "
            f"{span} | {row['chapters']} | {mark} |"
        )
    leftover = [item for item in _canon_volumes(canon) if item["volume"] in ("", "未标注分卷")]
    if leftover:
        spans = "、".join(f"{item['start_seq']}–{item['end_seq']}" for item in leftover)
        lines += ["", f"- 仍有未标注分卷：{spans}（共 {len(unlabeled)} 章），需重新运行 `mj build`。"]

    lines += [
        "",
        "## 八、结论",
        "",
        f"- 起点原始正文条目 {len(story)} 条；去掉空标题与重号条目后 {len(distinct)} 条。",
        f"- 底本 {len(canon)} 章；差值 {len(canon)-len(distinct):+d}，来自底本保留的非官方异文"
        "（如《势在必得》）与个别标题/版本差异。",
        f"- 缺章 {len(missing)}、相邻重复版本 {len(duplicates)}；2026-11-27 已完成补缺、去重、重排。",
        f"- 分卷 {len(volumes)} 卷，已对齐 {summary['volumes_aligned']} 卷，未标注 {summary['unlabeled_volumes']} 章。",
        "- 旧→新 `seq` 映射在 `data/30_index/migration.json`；下游文档/人物志需按此重新对锚。",
        "",
    ]
    report = "\n".join(lines)

    if write:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(report, encoding="utf-8")
        _write_missing_list(missing, canon)
        print(f"官方目录比对: {REPORT_PATH}")
        print(f"缺章清单: {MISSING_PATH}")
    for key, value in summary.items():
        print(f"  {key}: {value}")
    return summary


# 2026-11-27 人工核对底本前后章后确定的插入点
INSERT_HINTS = {
    "妖文再现": "底本 seq 584《石符与兽晶》之后、585《以牙还牙》之前",
    "斩杀大修": "底本 seq 1230《半途截杀》之后、1231《势在必得》之前",
    "奇毒再现": "底本 seq 1621《金乌真火》之后、1622《各呈心机》之前",
    "杀戮": "同上，紧接《奇毒再现》",
    "意外来客": "同上，紧接《杀戮》",
    "蟹道人": "底本 seq 2102《反戈》之后、2103《滞留》之前",
    "任务": "底本 seq 2144《木界三十六天绝阵》之后、2145《二号阵眼》之前",
    "回归": "底本 seq 2359《退走》之后、2360《万灵血玺》之前",
}


def _insert_hint(item: dict, canon: list[dict]) -> str:
    name = (item.get("name") or "").strip()
    if name in INSERT_HINTS:
        return INSERT_HINTS[name]
    for chapter in canon:
        if item.get("num") and chapter["src_num"] == item["num"]:
            return f"底本 seq {chapter['seq']}（同源编号）"
    return "待人工定位"


def _write_missing_list(missing: list[dict], canon: list[dict]) -> None:
    lines = [
        "# 缺章清单（起点目录比对）",
        "",
        "> 由 `python3 tools/mj.py official` 生成。",
    ]
    if missing:
        lines.append("> 正文未补，不要直接插入 `原著/章节/`。")
    else:
        lines.append("> 暂无缺章。2026-11-27 补齐的 8 章正文见 `data/00_official/gaps/`。")
    lines += [
        "",
        "| # | 起点章号 | 标题 | 起点字数 | 插入提示 | 起点链接 |",
        "|---|---|---|---|---|---|",
    ]
    if not missing:
        lines.append("| — | — | 无缺章 | — | 已补齐 | — |")
    for index, item in enumerate(missing, start=1):
        url = "https:" + item["url"] if item["url"].startswith("//") else item["url"]
        lines.append(
            f"| {index} | 第{item['num']}章 | {item['name'] or '（无题）'} | "
            f"{item['words']} | {_insert_hint(item, canon)} | {url} |"
        )
    if missing:
        lines += [
            "",
            "补齐正文需要另一个完整文本源；起点 VIP 章节的归档只有试读片段。",
            "",
        ]
    path = Path(MISSING_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
