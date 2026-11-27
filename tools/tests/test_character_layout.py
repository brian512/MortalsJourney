"""人物分篇、目录与索引的回归测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mjlib.arcs import ARC_LABEL, arc_of, in_arc  # noqa: E402
from mjlib.biographies import (  # noqa: E402
    character_dir,
    ensure_character,
    render_arc_readme,
    render_skeleton,
)
from mjlib.characters import (  # noqa: E402
    NON_PERSON_TERMS,
    followed_by_person,
    is_known_collision,
    non_person_terms,
    render_markdown,
    trim_name,
)
from mjlib.textio import BIO_DIR, DOCS, read_json  # noqa: E402


class ArcTest(unittest.TestCase):
    def test_explicit_arc(self):
        self.assertEqual(arc_of({"name": "银月", "arc": "灵界"}), "灵界")
        self.assertEqual(arc_of({"name": "韩立", "arc": "人界"}), "人界")

    def test_arc_suffix_normalized(self):
        self.assertEqual(arc_of({"name": "银月", "arc": "灵界篇"}), "灵界")
        self.assertEqual(arc_of({"name": "韩立", "arc": "人界篇"}), "人界")

    def test_tag_fallback(self):
        self.assertEqual(arc_of({"name": "某某", "tags": ["魔族"]}), "灵界")
        self.assertEqual(arc_of({"name": "某某", "tags": ["妖族"]}), "灵界")
        self.assertEqual(arc_of({"name": "某某", "tags": ["人界"]}), "人界")
        self.assertEqual(arc_of({"name": "某某", "tags": []}), "人界")

    def test_boundary(self):
        self.assertTrue(in_arc(1, "人界"))
        self.assertTrue(in_arc(1263, "人界"))
        self.assertFalse(in_arc(1264, "人界"))
        self.assertTrue(in_arc(1264, "灵界"))
        self.assertTrue(in_arc(2439, "灵界"))


class SkeletonTest(unittest.TestCase):
    def test_contains_arc_and_cross(self):
        entry = {
            "name": "韩立",
            "aliases": ["二愣子"],
            "tags": ["主角"],
            "arc": "人界",
            "cross": True,
        }
        text = render_skeleton(entry, None)
        self.assertIn("# 韩立", text)
        self.assertIn("篇：人界篇", text)
        self.assertIn("跨篇：是", text)
        self.assertIn("标签：主角", text)
        self.assertIn("出现次数：待统计", text)

    def test_character_dir_uses_arc(self):
        target = character_dir("银月", {"name": "银月", "arc": "灵界"})
        self.assertEqual(target, BIO_DIR / ARC_LABEL["灵界"] / "银月")
        target = character_dir("韩立", {"name": "韩立", "arc": "人界"})
        self.assertEqual(target, BIO_DIR / ARC_LABEL["人界"] / "韩立")

    def test_alias_resolves_to_canonical(self):
        target = ensure_character("南宫屏")
        self.assertEqual(target, BIO_DIR / ARC_LABEL["人界"] / "南宫婉")


class RenderTest(unittest.TestCase):
    def test_arc_readme_has_links_and_cross(self):
        entries = [
            {"name": "韩立", "tags": ["主角"], "arc": "人界", "cross": True},
            {"name": "何仙师", "tags": ["人界"], "arc": "人界"},
        ]
        stats = {
            "韩立": {"count": 10, "first_seq": 1, "last_seq": 100, "companions": []},
            "何仙师": {"count": 1, "first_seq": 412, "last_seq": 412, "companions": []},
        }
        text = render_arc_readme("人界", entries, stats)
        self.assertIn("# 人界篇", text)
        self.assertIn("[韩立](./韩立/人物志.md)", text)
        self.assertIn("[何仙师](./何仙师/人物志.md)", text)
        self.assertIn("跨篇", text)
        self.assertIn("## 篇内节点", text)

    def test_index_groups_by_arc(self):
        stats = {
            "韩立": {
                "name": "韩立",
                "arc": "人界",
                "cross": True,
                "tags": ["主角"],
                "count": 10,
                "first_seq": 1,
                "last_seq": 100,
                "companions": [],
            },
            "银月": {
                "name": "银月",
                "arc": "灵界",
                "cross": True,
                "tags": ["妖族"],
                "count": 5,
                "first_seq": 614,
                "last_seq": 2000,
                "companions": [],
            },
        }
        text = render_markdown(stats, {"candidates": []})
        self.assertIn("## 人界篇（第 1–1263 章）", text)
        self.assertIn("## 灵界篇（第 1264–2439 章）", text)
        self.assertIn("[韩立](./人界篇/韩立/人物志.md)（跨篇）", text)
        self.assertIn("[银月](./灵界篇/银月/人物志.md)（跨篇）", text)


class PendingCandidateTest(unittest.TestCase):
    """待考人物的抽取：切断、排重、非人名过滤。"""

    def test_trim_name_cuts_at_particle(self):
        self.assertEqual(trim_name("许火的老"), "许火")
        self.assertEqual(trim_name("张铁的童"), "张铁")
        self.assertEqual(trim_name("镇长的老"), "镇长")
        self.assertEqual(trim_name("白果儿的"), "白果儿")

    def test_trim_name_strips_leading_particle(self):
        self.assertEqual(trim_name("是万事通"), "万事通")
        self.assertEqual(trim_name("的他"), "")

    def test_trim_name_keeps_clean_names(self):
        self.assertEqual(trim_name("谷双蒲"), "谷双蒲")
        self.assertEqual(trim_name("温青"), "温青")

    def test_known_collision(self):
        known = {"金光上人", "南宫婉"}
        self.assertTrue(is_known_collision("金光", known), "候选是已知名的前缀")
        self.assertTrue(is_known_collision("南宫婉堂", known), "已知名是候选的前缀")
        self.assertFalse(is_known_collision("温青", known))

    def test_followed_by_person(self):
        text = "名叫许火的老者，轻咳了一声"
        self.assertTrue(followed_by_person(text, text.index("许火") + 2))
        text = "那名叫温青的蒙面女子已经摘下面纱"
        self.assertTrue(followed_by_person(text, text.index("温青") + 2))
        text = "名叫玄阴经的东西"
        self.assertFalse(followed_by_person(text, text.index("玄阴经") + 3))
        text = "自称修炼了巫法之道"
        self.assertFalse(followed_by_person(text, text.index("修炼") + 2))

    def test_non_person_terms_are_loaded(self):
        terms = non_person_terms()
        self.assertTrue(NON_PERSON_TERMS.exists())
        self.assertIn("散修", terms)
        self.assertIn("阴冥兽", terms)

    def test_non_person_terms_are_well_formed(self):
        payload = read_json(NON_PERSON_TERMS)
        seen = set()
        for item in payload["terms"]:
            self.assertTrue(item.get("name"), item)
            self.assertNotIn(item["name"], seen, "非人名清单里重复")
            self.assertTrue(item.get("kind"), item["name"])
            self.assertTrue(item.get("note"), item["name"])
            seen.add(item["name"])


class GlossaryTest(unittest.TestCase):
    def setUp(self):
        self.payload = read_json(DOCS / "glossary" / "characters.json")
        self.entries = self.payload["characters"]

    def test_every_entry_has_arc(self):
        for entry in self.entries:
            self.assertIn(entry.get("arc"), {"人界", "灵界"}, entry["name"])

    def test_names_unique(self):
        names = [entry["name"] for entry in self.entries]
        self.assertEqual(len(names), len(set(names)))

    def test_aliases_unique_and_not_names(self):
        names = {entry["name"] for entry in self.entries}
        seen = set()
        for entry in self.entries:
            for alias in entry.get("aliases", []):
                self.assertNotIn(alias, names, f"{alias} 已是人物名")
                self.assertNotIn(alias, seen, f"{alias} 被多个条目复用")
                seen.add(alias)

    def test_cross_is_boolean(self):
        for entry in self.entries:
            if "cross" in entry:
                self.assertIsInstance(entry["cross"], bool, entry["name"])

    def test_known_entries(self):
        names = {entry["name"] for entry in self.entries}
        for name in ("何仙师", "石昆", "千秋圣女", "许蛟", "奎焕"):
            self.assertIn(name, names)

    def test_every_character_has_directory(self):
        for entry in self.entries:
            target = (
                BIO_DIR
                / ARC_LABEL[entry["arc"]]
                / entry["name"]
                / "人物志.md"
            )
            self.assertTrue(target.exists(), entry["name"])


if __name__ == "__main__":
    unittest.main()
