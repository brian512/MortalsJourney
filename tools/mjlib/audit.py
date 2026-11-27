"""语料审计：统计、结构异常、残留广告、疑似错字。"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path

from .textio import CANON_DIR, DOCS, INDEX_DIR, PROOFREAD_DIR, CORRECTIONS, read_json, write_json

# 只做「提示」不做替换的规则。pattern 命中后把上下文交给人工/AI 复核。
TYPO_RULES = []


RESIDUAL_AD = re.compile(
    r"请看小说网|小说网|qidian|月票|推荐票|未完待续|更新最快|手打更新|"
    r"www\.|http|手机阅读|书友|订阅|txt小说|电子书",
    re.I,
)

NOISE_RE = re.compile(r"[龘垩洌丶丨丿]")


def corpus_path():
    """优先审计校勘稿；没有校勘稿时退回底本。"""
    proofread = PROOFREAD_DIR / "novel.jsonl"
    return proofread if proofread.exists() else CANON_DIR / "novel.jsonl"


def raw_encoding_label(source: str) -> str:
    """按字节判断底本编码，报告里不写死编码名。"""
    try:
        data = Path(source).read_bytes()
    except OSError:
        return "编码未知"
    if data.startswith(b"\xef\xbb\xbf"):
        return "UTF-8 BOM"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "GB18030"
    return "UTF-8"


def iter_paragraphs(limit: int | None = None):
    path = corpus_path()
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            chapter = json.loads(line)
            for paragraph in chapter["paragraphs"]:
                yield chapter["seq"], chapter["title"], paragraph


def load_typo_rules() -> list[dict]:
    path = CORRECTIONS / "rules" / "typos.json"
    if path.exists():
        payload = read_json(path)
        return payload.get("rules", [])
    return []


def find_typos(limit_per_rule: int = 8) -> tuple[list[dict], dict[str, int]]:
    rules = load_typo_rules()
    if not rules:
        return [], {}
    compiled = [(item["name"], re.compile(item["pattern"])) for item in rules]
    hits: dict[str, list[dict]] = {name: [] for name, _ in compiled}
    counts: collections.Counter = collections.Counter()

    for seq, title, paragraph in iter_paragraphs():
        for name, pattern in compiled:
            matches = list(pattern.finditer(paragraph))
            if not matches:
                continue
            counts[name] += len(matches)
            if len(hits[name]) < limit_per_rule:
                match = matches[0]
                start = max(0, match.start() - 12)
                end = min(len(paragraph), match.end() + 12)
                hits[name].append(
                    {
                        "seq": seq,
                        "chapter": title,
                        "context": paragraph[start:end],
                        "match": match.group(0),
                    }
                )
    return [{"name": name, "hits": hits[name]} for name, _ in compiled if hits[name]], dict(counts)


def residual_stats() -> dict:
    noise_counts: collections.Counter = collections.Counter()
    ad_samples: list[dict] = []
    ad_count = 0
    noise_samples: list[dict] = []
    pinyin_samples: list[dict] = []

    for seq, title, paragraph in iter_paragraphs():
        for match in NOISE_RE.finditer(paragraph):
            noise_counts[match.group(0)] += 1
            if len(noise_samples) < 10:
                start = max(0, match.start() - 10)
                noise_samples.append(
                    {"seq": seq, "context": paragraph[start : match.end() + 10]}
                )
        if RESIDUAL_AD.search(paragraph):
            ad_count += 1
            if len(ad_samples) < 15:
                ad_samples.append({"seq": seq, "context": paragraph[:80]})
        pinyin = re.search(r"[\u4e00-\u9fa5][a-zA-Z]{2,}[\u4e00-\u9fa5]", paragraph)
        if pinyin and len(pinyin_samples) < 10:
            pinyin_samples.append({"seq": seq, "context": paragraph[:80]})

    return {
        "noise_chars": dict(noise_counts),
        "noise_samples": noise_samples,
        "residual_ad_paragraphs": ad_count,
        "ad_samples": ad_samples,
        "pinyin_samples": pinyin_samples,
    }


def chapter_length_table(chapters: list[dict]) -> dict:
    lengths = sorted((c["chars"] for c in chapters), reverse=True)
    short = [c for c in chapters if c["chars"] < 300]
    long = lengths[:5]
    return {
        "short": short[:20],
        "short_count": len(short),
        "longest": long,
        "median": lengths[len(lengths) // 2] if lengths else 0,
    }


def render_report(index: dict, typos: list[dict], typo_counts: dict, residual: dict) -> str:
    stats = index["stats"]
    anomalies = index["anomalies"]
    chapters = index["chapters"]
    length = chapter_length_table(chapters)

    lines: list[str] = []
    add = lines.append

    add("# 《凡人修仙传》语料审计报告")
    add("")
    add("> 由 `tools/mj.py audit` 自动生成。存在校勘稿时统计 `data/40_proofread/`，否则统计 `data/20_canon/`。")
    add("")
    add("## 一、总览")
    add("")
    source_name = Path(index["stats"]["source"]).name
    add(f"- 原始文件：`原著/原文/{source_name}`（{raw_encoding_label(index['stats']['source'])}）")
    add(f"- 整理后可读正文：**{stats['chars']:,}** 字")
    add(f"- 章节数：**{stats['chapters']}**")
    add(f"- 平均章长：{stats['avg_chars']} 字；中位数：{length['median']} 字")
    add(f"- 含作者感言/广告被清洗记录的章节：{stats['with_notes']}")
    add(f"- 带结构标记的章节：{stats['flagged']}")
    add("")

    add("## 二、分卷结构")
    add("")
    add("| 分卷 | 起止章 | 章数 |")
    add("|---|---|---|")
    for volume in index["volumes"]:
        add(f"| {volume['volume']} | {volume['start_seq']}–{volume['end_seq']} | {volume['chapters']} |")
    add("")

    add("## 三、结构异常")
    add("")
    add(f"- 原始标题行：{anomalies['headings']} 条；合并重复标题：{anomalies['merged_headings']} 条")
    add(f"- 保留章节：{anomalies['kept']}；按正文去重丢弃：{anomalies['dropped_duplicates']}")
    add(f"- 空章：{len(anomalies['empty_sections'])}；短章（<300 字）：{length['short_count']}")
    add(f"- 源编号缺失：{len(anomalies['src_num_missing'])} 个；同号不同文：{len(anomalies['number_conflicts'])} 组")
    add("")

    if anomalies["number_conflicts"]:
        add("### 同号不同文（章节编号错乱）")
        add("")
        add("| 源编号 | 出现位置（整理后章号/标题） |")
        add("|---|---|")
        for row in anomalies["number_conflicts"][:30]:
            cells = "；".join(
                f"第{item['seq']}章《{item['title']}》({item['chars']}字)"
                for item in row["chapters"]
            )
            add(f"| {row['src_num']} | {cells} |")
        add("")

    if anomalies["empty_sections"]:
        add("### 空章")
        add("")
        for item in anomalies["empty_sections"][:30]:
            add(f"- 第{item['seq']}章（源第{item['src_num']}章）《{item['title']}》")
        add("")

    if anomalies["duplicate_bodies"]:
        add("### 整章重复（已丢弃后出现者）")
        add("")
        for item in anomalies["duplicate_bodies"][:30]:
            add(
                f"- 源第{item['src_num']}章《{item['title']}》重复自第"
                f"{item['duplicate_of_seq']}章（源第{item['duplicate_of_src_num']}章）"
            )
        add("")

    add("## 四、源编号缺号")
    add("")
    missing = anomalies["src_num_missing"]
    add(f"共 {len(missing)} 个缺号：")
    add("")
    add("、".join(str(n) for n in missing))
    add("")

    add("## 五、残留广告与水印")
    add("")
    add(f"- 仍命中广告关键词的正文段落：**{residual['residual_ad_paragraphs']}** 段")
    add("")
    if residual["ad_samples"]:
        add("| 章 | 片段 |")
        add("|---|---|")
        for sample in residual["ad_samples"]:
            add(f"| {sample['seq']} | {sample['context']} |")
        add("")

    add("## 六、乱码字符")
    add("")
    if residual["noise_chars"]:
        add("| 字符 | 出现次数 |")
        add("|---|---|")
        for char, count in sorted(residual["noise_chars"].items(), key=lambda kv: -kv[1]):
            add(f"| `{char}` | {count} |")
    else:
        add("未发现已知乱码字符。")
    add("")

    add("## 七、疑似错字（待 AI/人工复核）")
    add("")
    add("| 类型 | 命中次数 | 示例 |")
    add("|---|---|---|")
    for group in typos:
        name = group["name"]
        sample = group["hits"][0]
        add(
            f"| {name} | {typo_counts.get(name, 0)} | 第{sample['seq']}章："
            f"…{sample['context']}… |"
        )
    add("")

    add("## 八、下一步")
    add("")
    add("1. 对「同号不同文」「源编号缺失」区域按剧情顺序人工确认后再定稿。")
    add("2. 用 `corrections/rules/safe_fixes.json` 跑高置信替换，生成 `data/40_proofread/`。")
    add("3. 逐批做 AI 校勘：错别字、漏字、重复段、标点。每批留 diff 日志。")
    add("4. 全量校勘完成后再进入动画改编与人物主线，避免在错误底本上做二次创作。")
    add("")
    return "\n".join(lines) + "\n"


def run() -> dict:
    index = read_json(INDEX_DIR / "index.json")
    typos, typo_counts = find_typos()
    residual = residual_stats()
    report = render_report(index, typos, typo_counts, residual)

    report_dir = DOCS / "报告"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "校勘审计.md"
    report_path.write_text(report, encoding="utf-8")

    payload = {
        "typos": typos,
        "typo_counts": typo_counts,
        "residual": residual,
        "length": chapter_length_table(index["chapters"]),
    }
    write_json(INDEX_DIR / "audit.json", payload)

    # 同时向终端输出精简摘要
    print(report_path)
    print(f"残留广告段落: {residual['residual_ad_paragraphs']}")
    print(f"疑似错字命中: {sum(typo_counts.values())}")
    return payload
