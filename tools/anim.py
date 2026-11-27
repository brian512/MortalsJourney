#!/usr/bin/env python3
"""B 站动画素材整理：一集一个目录。

目录约定：

    B站小说/
      第001集/
        素材/          # 字幕、台词.json、场景.json、导入记录
        成稿/          # 01.md、02.md ...（小说成稿）
        工作单.md      # 小说化工作单
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANIM_DIR = ROOT / "B站小说"

SRT_TIME = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
ASS_TIME = re.compile(r"(\d+):(\d{2}):(\d{2})[.:](\d{2})")
ASS_TAG = re.compile(r"\{[^}]*\}")


def parse_timestamp(hours: str, minutes: str, seconds: str, fraction: str) -> float:
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(fraction) / (10 ** len(fraction))
    )


def parse_srt(text: str) -> list[dict]:
    lines = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    for block in blocks:
        rows = [row.strip() for row in block.split("\n") if row.strip()]
        if not rows:
            continue
        time_index = next((i for i, row in enumerate(rows) if "-->" in row), None)
        if time_index is None:
            continue
        match = SRT_TIME.search(rows[time_index])
        if not match:
            continue
        start = parse_timestamp(*match.groups()[:4])
        end = parse_timestamp(*match.groups()[4:])
        content = " ".join(rows[time_index + 1 :]).strip()
        if content:
            lines.append({"start": round(start, 3), "end": round(end, 3), "text": content})
    return lines


def parse_ass(text: str) -> list[dict]:
    lines = []
    in_events = False
    for row in text.replace("\r\n", "\n").split("\n"):
        row = row.strip()
        if row.lower().startswith("[events]"):
            in_events = True
            continue
        if row.startswith("[") and row.endswith("]"):
            in_events = False
            continue
        if not in_events or not row.lower().startswith("dialogue:"):
            continue
        parts = row.split(",", 9)
        if len(parts) < 10:
            continue
        start_match = ASS_TIME.search(parts[1])
        end_match = ASS_TIME.search(parts[2])
        if not start_match or not end_match:
            continue
        start = parse_timestamp(*start_match.groups())
        end = parse_timestamp(*end_match.groups())
        content = ASS_TAG.sub("", parts[9]).replace("\\N", " ").strip()
        if content:
            lines.append({"start": round(start, 3), "end": round(end, 3), "text": content})
    return lines


def parse_bilibili_json(payload) -> list[dict]:
    body = payload.get("body") if isinstance(payload, dict) else payload
    if not isinstance(body, list):
        raise ValueError("B 站字幕 JSON 需要 body 数组")
    lines = []
    for item in body:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        start = float(item.get("from", item.get("start", 0)))
        end = float(item.get("to", item.get("end", start + 2)))
        lines.append({"start": round(start, 3), "end": round(end, 3), "text": content})
    return lines


def parse_file(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8", errors="replace")
    if suffix == ".json":
        return parse_bilibili_json(json.loads(text))
    if suffix in (".ass", ".ssa"):
        return parse_ass(text)
    return parse_srt(text)


def episode_dir(number: int) -> Path:
    return ANIM_DIR / f"第{number:03d}集"


def ensure_episode(number: int, title: str = "") -> Path:
    directory = episode_dir(number)
    (directory / "素材").mkdir(parents=True, exist_ok=True)
    (directory / "成稿").mkdir(parents=True, exist_ok=True)
    meta_path = directory / "meta.json"
    if not meta_path.exists():
        meta_path.write_text(
            json.dumps(
                {"episode": number, "title": title or f"第{number}集"},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    readme = directory / "README.md"
    if not readme.exists():
        readme.write_text(
            f"""# 第 {number} 集

- 素材：`素材/`（字幕、台词.json、场景.json、导入记录）
- 工作单：`工作单.md`
- 成稿：`成稿/`（01.md、02.md …）

流程：

```bash
python3 tools/anim.py ingest B站小说/第{number:03d}集/素材/ep{number:03d}.srt --episode {number}
python3 tools/anim.py outline --episode {number}
python3 tools/anim.py brief {number} --write
```
""",
            encoding="utf-8",
        )
    material_readme = directory / "素材" / "README.md"
    if not material_readme.exists():
        material_readme.write_text(
            "# 素材\n\n- `epXXX.srt` / `.ass` / `.json`：原始字幕\n"
            "- `台词.json`：`anim.py ingest` 生成\n"
            "- `场景.json`：`anim.py outline` 生成\n"
            "- `导入记录.json`：素材来源记录\n",
            encoding="utf-8",
        )
    output_readme = directory / "成稿" / "README.md"
    if not output_readme.exists():
        output_readme.write_text(
            "# 成稿\n\n每集 1–2 章，命名 `01.md`、`02.md`。\n"
            "文风与流程见 `.cursor/skills/animation-novelize`。\n",
            encoding="utf-8",
        )
    return directory


def cmd_new(args: argparse.Namespace) -> None:
    directory = ensure_episode(args.episode, args.title or "")
    print(f"已创建: {directory}")


def cmd_ingest(args: argparse.Namespace) -> None:
    for index, name in enumerate(args.files, start=1):
        path = Path(name)
        episode = args.episode or index
        directory = ensure_episode(episode)
        lines = parse_file(path)
        payload = {
            "episode": episode,
            "source": path.name,
            "lines": lines,
            "dialogue_chars": sum(len(line["text"]) for line in lines),
        }
        output = directory / "素材" / "台词.json"
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        record = directory / "素材" / "导入记录.json"
        history = json.loads(record.read_text(encoding="utf-8")) if record.exists() else []
        history.append({"source": path.name, "lines": len(lines)})
        record.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{path.name} -> {output}（{len(lines)} 条台词）")


def segment(lines: list[dict], gap: float = 4.0, max_lines: int = 18) -> list[dict]:
    scenes: list[dict] = []
    current: list[dict] = []
    for line in lines:
        if current:
            last = current[-1]
            if line["start"] - last["end"] > gap or len(current) >= max_lines:
                scenes.append(build_scene(len(scenes) + 1, current))
                current = []
        current.append(line)
    if current:
        scenes.append(build_scene(len(scenes) + 1, current))
    return scenes


def build_scene(number: int, lines: list[dict]) -> dict:
    return {
        "scene": number,
        "start": lines[0]["start"],
        "end": lines[-1]["end"],
        "lines": lines,
        "chars": sum(len(line["text"]) for line in lines),
    }


def iter_episode_files():
    if not ANIM_DIR.exists():
        return
    for directory in sorted(ANIM_DIR.glob("第*集")):
        dialogue = directory / "素材" / "台词.json"
        if dialogue.exists():
            yield directory, dialogue


def cmd_outline(args: argparse.Namespace) -> None:
    for directory, dialogue_path in iter_episode_files():
        payload = json.loads(dialogue_path.read_text(encoding="utf-8"))
        if args.episode and payload["episode"] != args.episode:
            continue
        scenes = segment(payload["lines"], gap=args.gap, max_lines=args.max_lines)
        outline = {
            "episode": payload["episode"],
            "source": payload["source"],
            "scenes": scenes,
            "stats": {
                "scenes": len(scenes),
                "lines": len(payload["lines"]),
                "dialogue_chars": payload["dialogue_chars"],
                "duration": round(payload["lines"][-1]["end"], 1) if payload["lines"] else 0,
            },
        }
        output = directory / "素材" / "场景.json"
        output.write_text(json.dumps(outline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"第{payload['episode']:03d}集: {len(scenes)} 场，"
            f"{payload['dialogue_chars']} 字台词 -> {output}"
        )


def render_brief(outline: dict, meta: dict) -> str:
    lines = [
        f"# 第 {outline['episode']} 集 小说化工作单",
        "",
        f"- 标题：{meta.get('title', '')}",
        f"- 素材：{outline.get('source', '')}",
        f"- 场景：{outline['stats']['scenes']}，台词：{outline['stats']['lines']} 条",
        f"- 台词字数：{outline['stats']['dialogue_chars']}",
        "",
        "## 原著对锚",
        "",
        "- 对应原著章：",
        "- 出场人物：",
        "- 动画与原著差异：",
        "",
    ]
    for scene in outline["scenes"]:
        lines.append(f"## 场景 {scene['scene']}  [{scene['start']:.1f}s - {scene['end']:.1f}s]")
        lines.append("")
        for line in scene["lines"]:
            lines.append(f"- {line['text']}")
        lines.append("")
    lines.extend(
        [
            "## 本章钩子",
            "",
            "- ",
            "",
            "## 成稿计划",
            "",
            "- 01.md：",
            "- 02.md：",
            "",
        ]
    )
    return "\n".join(lines)


def cmd_brief(args: argparse.Namespace) -> None:
    directory = episode_dir(args.episode)
    path = directory / "素材" / "场景.json"
    if not path.exists():
        raise SystemExit(f"缺少 {path}，先运行 anim.py outline --episode {args.episode}")
    outline = json.loads(path.read_text(encoding="utf-8"))
    meta_path = directory / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    text = render_brief(outline, meta)
    if args.write:
        (directory / "工作单.md").write_text(text, encoding="utf-8")
        print(f"已写入: {directory / '工作单.md'}")
    else:
        print(text)


def cmd_status(args: argparse.Namespace) -> None:
    found = False
    for directory, dialogue_path in iter_episode_files():
        found = True
        payload = json.loads(dialogue_path.read_text(encoding="utf-8"))
        scene = directory / "素材" / "场景.json"
        brief = directory / "工作单.md"
        outputs = [item for item in (directory / "成稿").glob("*.md") if item.name != "README.md"]
        print(
            f"{directory.name}: 台词 {payload['dialogue_chars']} 字 / "
            f"场景 {'有' if scene.exists() else '无'} / "
            f"工作单 {'有' if brief.exists() else '无'} / 成稿 {len(outputs)} 篇"
        )
    if not found:
        print("尚无已导入字幕的集。先运行 anim.py new --episode 1，再把字幕放进 素材/。")


def main() -> None:
    parser = argparse.ArgumentParser(description="B 站动画素材整理")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="创建一集目录")
    new.add_argument("--episode", type=int, required=True)
    new.add_argument("--title", help="集标题")
    new.set_defaults(func=cmd_new)

    ingest = sub.add_parser("ingest", help="导入字幕文件")
    ingest.add_argument("files", nargs="+")
    ingest.add_argument("--episode", type=int, help="只给一个文件时指定集数")
    ingest.set_defaults(func=cmd_ingest)

    outline = sub.add_parser("outline", help="生成分集场景大纲")
    outline.add_argument("--episode", type=int)
    outline.add_argument("--gap", type=float, default=4.0, help="场景切分的时间间隔（秒）")
    outline.add_argument("--max-lines", type=int, default=18)
    outline.set_defaults(func=cmd_outline)

    brief = sub.add_parser("brief", help="输出/写入小说化工作单")
    brief.add_argument("episode", type=int)
    brief.add_argument("--write", action="store_true", help="写入 工作单.md")
    brief.set_defaults(func=cmd_brief)

    status = sub.add_parser("status", help="查看各集进度")
    status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
