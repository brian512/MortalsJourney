"""中文数字与阿拉伯数字互转。

语料中的章节编号混用了「第一千二百三十三章」「第三零四章」「第2151章」
等写法，解析时必须兼容缺位、重码和阿拉伯数字。
"""

from __future__ import annotations

CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}
NUM_CHARS = "".join(CN_DIGITS) + "".join(CN_UNITS) + "万0-9０-９"


def cn_to_int(text: str) -> int:
    """把章节编号转成整数，容错缺位写法。

    - 二〇一二 / 二零一二 -> 2012
    - 三零四             -> 304（三位逐字写，没有单位词）
    - 一千零一十         -> 1010
    """
    text = text.strip().translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    if not text:
        return 0
    if text.isdigit():
        return int(text)

    # 没有单位词时按逐位数字拼接，如「一二三」按 123 处理会误伤，
    # 但章节编号里逐位写法只会用于补零（三零四），这里按位拼接是安全的。
    if not any(ch in CN_UNITS or ch == "万" for ch in text):
        digits = [str(CN_DIGITS[ch]) for ch in text if ch in CN_DIGITS]
        return int("".join(digits)) if digits else 0

    total = 0  # 万以上累积
    section = 0  # 当前万以内的段
    number = 0  # 尚未乘单位的数字
    for ch in text:
        if ch in CN_DIGITS:
            number = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
        elif ch == "万":
            total += (section + number) * 10000
            section = 0
            number = 0
    return total + section + number


def int_to_cn(number: int) -> str:
    """整数转中文编号，覆盖 1..99999 的章节范围。"""
    if number <= 0:
        raise ValueError(f"编号必须为正整数: {number}")

    digits = "零一二三四五六七八九"
    units = ["", "十", "百", "千"]
    if number < 10000:
        out = []
        text = str(number)
        length = len(text)
        zero_pending = False
        for index, ch in enumerate(text):
            digit = int(ch)
            unit_index = length - index - 1
            if digit == 0:
                zero_pending = True
                continue
            if zero_pending and out:
                out.append("零")
            zero_pending = False
            # 一十X 习惯写作 十X
            if not (digit == 1 and unit_index == 1 and not out):
                out.append(digits[digit])
            out.append(units[unit_index])
        text_out = "".join(out)
        if text_out.startswith("二千"):
            text_out = "两千" + text_out[2:]
        return text_out

    high, low = divmod(number, 10000)
    head = int_to_cn(high) + "万"
    if low == 0:
        return head
    if low < 1000:
        head += "零"
    return head + int_to_cn(low)
