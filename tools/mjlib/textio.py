"""文件与文本读写工具。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA = PROJECT_ROOT / "data"
OFFICIAL_DIR = DATA / "00_official"
RAW_DIR = PROJECT_ROOT / "原著" / "原文"
NORMALIZED_DIR = DATA / "10_normalized"
CANON_DIR = DATA / "20_canon"
CANON_CHAPTER_DIR = PROJECT_ROOT / "原著" / "章节"
INDEX_DIR = DATA / "30_index"
INDEX_EXPORT_DIR = PROJECT_ROOT / "原著" / "索引"
PROOFREAD_DIR = DATA / "40_proofread"
BIO_DIR = PROJECT_ROOT / "列传"
ANIM_DIR = PROJECT_ROOT / "B站小说"
DOCS = PROJECT_ROOT / "docs"
CORRECTIONS = PROJECT_ROOT / "corrections"


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("unknown", raw, 0, len(raw), f"无法识别编码: {path}")


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_paragraphs(path: Path) -> list[str]:
    """按空行/换行切段，去掉首尾空白与空行。"""
    text = normalize_newlines(read_text(path))
    return [line.strip() for line in text.split("\n") if line.strip()]


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


_FULLWIDTH = str.maketrans("０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ", "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")


def normalize_chars(text: str) -> str:
    """统一全角字母数字与常见空白，保留中文标点原貌。"""
    text = text.translate(_FULLWIDTH)
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def iter_files(directory: Path, pattern: str) -> Iterable[Path]:
    yield from sorted(directory.glob(pattern))
