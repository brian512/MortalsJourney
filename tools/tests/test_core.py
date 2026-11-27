"""核心解析与清洗的回归测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mjlib.clean import classify_removed, strip_inline_ads  # noqa: E402
from mjlib.headings import parse_heading, parse_headings  # noqa: E402
from mjlib.merge import _decode, apply_paragraph_edits  # noqa: E402
from mjlib.numerals import cn_to_int, int_to_cn  # noqa: E402
from mjlib.official import load_catalog  # noqa: E402
from mjlib.volumes import align_volumes, load_volumes, normalize_title, volume_label  # noqa: E402


class NumeralsTest(unittest.TestCase):
    def test_cn_to_int(self):
        cases = {
            "一": 1,
            "十": 10,
            "十一": 11,
            "二十": 20,
            "一百零一": 101,
            "两百零三": 203,
            "三零四": 304,
            "一千九百七十一": 1971,
            "两千一百五十二": 2152,
            "第2151": 0,
        }
        for text, expected in cases.items():
            if text.startswith("第"):
                continue
            self.assertEqual(cn_to_int(text), expected, text)

    def test_int_to_cn(self):
        cases = {
            1: "一",
            10: "十",
            11: "十一",
            101: "一百零一",
            110: "一百一十",
            1010: "一千零一十",
            2152: "两千一百五十二",
            2434: "两千四百三十四",
        }
        for number, expected in cases.items():
            self.assertEqual(int_to_cn(number), expected, number)


class HeadingTest(unittest.TestCase):
    def test_standard(self):
        heading = parse_heading("第一章山边小村")
        self.assertIsNotNone(heading)
        self.assertEqual(heading.num, 1)
        self.assertEqual(heading.title, "山边小村")

    def test_volume_prefix(self):
        heading = parse_heading("第五卷名震一方第六百四十八章至木灵婴")
        self.assertIsNotNone(heading)
        self.assertEqual(heading.num, 648)
        self.assertEqual(heading.volume, "第5卷 名震一方")

    def test_missing_di(self):
        heading = parse_heading("四百五十五章意外频生")
        self.assertIsNotNone(heading)
        self.assertEqual(heading.num, 455)

    def test_digit_by_digit(self):
        heading = parse_heading("第三零四章内应")
        self.assertIsNotNone(heading)
        self.assertEqual(heading.num, 304)

    def test_duplicate_label(self):
        heading = parse_heading("第六百六十二章第六百六十二章闻风而逃")
        self.assertIsNotNone(heading)
        self.assertEqual(heading.title, "闻风而逃")

    def test_ad_suffix(self):
        heading = parse_heading("第两千一百三十章斗兽，到网址")
        self.assertIsNotNone(heading)
        self.assertEqual(heading.num, 2130)
        self.assertEqual(heading.title, "斗兽")

    def test_reject_author_note(self):
        self.assertIsNone(parse_heading("三章已经更新，月初向大家求月票了！"))
        self.assertIsNone(parse_heading("接上一章"))
        self.assertIsNone(parse_heading("（第一章）"))

    def test_merge_consecutive_duplicates(self):
        lines = ["第一卷第1章开端", "第一章开端", "正文第一段。"]
        headings = parse_headings(lines)
        self.assertEqual(len(headings), 1)
        self.assertEqual(headings[0].pos, 1)


class CleanTest(unittest.TestCase):
    def test_noise_chars_removed(self):
        text, _ = strip_inline_ads("他体垩内的法力激龘射而出。")
        self.assertEqual(text, "他体内的法力激射而出。")

    def test_bracket_ad_removed(self):
        text, _ = strip_inline_ads("他走了过去，≮www.Qinkan.net 请看小说网电子书≯然后停下。")
        self.assertNotIn("Qinkan", text)
        self.assertIn("他走了过去", text)

    def test_tail_marker_removed(self):
        text, _ = strip_inline_ads("他走进了山洞。(未完待续。如果您喜欢这部作品，欢迎您来起点投推荐票。)")
        self.assertEqual(text, "他走进了山洞。")

    def test_narrative_kept(self):
        result = classify_removed("韩立抬首望天，缓缓吐出一口浊气。")
        self.assertFalse(result.is_note)
        self.assertEqual(result.text, "韩立抬首望天，缓缓吐出一口浊气。")


class MergeEditTest(unittest.TestCase):
    def test_plain_replace(self):
        canon = "强忍着不让自己眼框中的泪珠流出来。"
        proof = "强忍着不让自己眼眶中的泪珠流出来。"
        self.assertEqual(apply_paragraph_edits(canon, canon, proof), proof)

    def test_insert_with_context(self):
        canon = "反而是村中屈一指的聪明孩子。"
        proof = "反而是村中屈指可数的聪明孩子。"
        self.assertEqual(apply_paragraph_edits(canon, canon, proof), proof)

    def test_line_with_ad_suffix_keeps_ad(self):
        canon = "他体垩内的法力激龘射而出。"
        proof = "他体内的法力激射而出。"
        raw = "他体垩内的法力激龘射而出，请看小说网。"
        result = apply_paragraph_edits(raw, canon, proof)
        self.assertIn("体内的法力激射而出", result)
        self.assertNotIn("垩", result)
        self.assertNotIn("龘", result)
        self.assertIn("请看小说网", result)

    def test_line_with_ad_after_edit(self):
        canon = "韩立往家里赶的时侯。"
        proof = "韩立往家里赶的时候。"
        raw = "韩立往家里赶的时侯。（未完待续）"
        result = apply_paragraph_edits(raw, canon, proof)
        self.assertIn("时候", result)
        self.assertIn("（未完待续）", result)


class VolumeAlignmentTest(unittest.TestCase):
    def test_official_spec_has_eleven_volumes(self):
        volumes = load_volumes()
        self.assertEqual([volume["number"] for volume in volumes], list(range(1, 12)))
        self.assertEqual(volume_label(volumes[0]), "第1卷 七玄门风云")
        self.assertEqual(volume_label(volumes[10]), "第11卷 真仙降世")

    def test_spec_matches_official_catalog(self):
        catalog = load_catalog()
        by_num = {
            item["num"]: item
            for item in catalog
            if item.get("is_story") and item.get("num")
        }
        for volume in load_volumes():
            item = by_num[volume["official_start_num"]]
            self.assertEqual(
                normalize_title(item["name"]),
                normalize_title(volume["start_title"]),
                volume["official_label"],
            )
            self.assertTrue(
                volume["name"] in item["title"] or volume["official_label"] in item["group"],
                volume["official_label"],
            )

    def test_align_uses_official_start_titles(self):
        titles = [
            "山边小村",
            "嘉元城",
            "选择",
            "孤岛、巨舟",
            "委身之举",
            "坠魔之地",
            "重返故地",
            "陌生之地",
            "任务",  # 第九卷卷首
            "闭关",  # 第九卷里的同名章，不能当成第十一卷卷首
            "雷阵",
            "闭关",  # 第十一卷卷首
        ]
        chapters = [
            SimpleNamespace(seq=index, title=title, volume="未标注分卷")
            for index, title in enumerate(titles, start=1)
        ]
        report = align_volumes(chapters)
        self.assertTrue(report["applied"])
        self.assertEqual([c.volume for c in chapters], [
            "第1卷 七玄门风云",
            "第2卷 初踏修仙路",
            "第3卷 魔道入侵",
            "第4卷 风起海外",
            "第5卷 名震一方",
            "第6卷 通天灵宝",
            "第7卷 纵横人界",
            "第8卷 初入灵界",
            "第9卷 灵界百族",
            "第9卷 灵界百族",
            "第10卷 魔界之战",
            "第11卷 真仙降世",
        ])
        self.assertEqual(report["volumes"][8]["start_seq"], 9)
        self.assertEqual(report["volumes"][10]["start_seq"], 12)

    def test_align_does_not_touch_chapters_when_anchor_missing(self):
        chapters = [SimpleNamespace(seq=1, title="山边小村", volume="未标注分卷")]
        report = align_volumes(chapters)
        self.assertFalse(report["applied"])
        self.assertEqual(chapters[0].volume, "未标注分卷")
        self.assertEqual(report["missing"][0]["number"], 2)


class RawEncodingTest(unittest.TestCase):
    def test_utf8_without_bom_stays_plain_utf8(self):
        text = "第一章 山边小村\r\n\r\n二愣子睁大着双眼。\r\n"
        decoded, encoding = _decode(text.encode("utf-8"))
        self.assertEqual(decoded, text)
        self.assertEqual(encoding, "utf-8")
        # 回写不能多出 BOM
        self.assertFalse(decoded.encode(encoding).startswith(b"\xef\xbb\xbf"))

    def test_utf8_with_bom_keeps_bom(self):
        text = "第一章\r\n"
        data = text.encode("utf-8-sig")
        decoded, encoding = _decode(data)
        self.assertEqual(decoded, text)
        self.assertEqual(encoding, "utf-8-sig")
        self.assertEqual(decoded.encode(encoding), data)

    def test_gb18030_still_detected(self):
        text = "第一章 山边小村\r\n"
        decoded, encoding = _decode(text.encode("gb18030"))
        self.assertEqual(decoded, text)
        self.assertEqual(encoding, "gb18030")


if __name__ == "__main__":
    unittest.main()
