"""表記ゆれをそろえる小さな関数たち。"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

# 和暦の元年の前年（令和1年 = 2019年）
ERA_BASE = {"令和": 2018, "平成": 1988}


def nfkc(text: str | None) -> str:
    """全角英数字・記号を半角にそろえ、前後の空白を取る。"""
    if text is None:
        return ""
    return unicodedata.normalize("NFKC", str(text)).strip()


def vendor_key(name: str | None) -> str:
    """重複判定用に取引先名をそろえる（空白をなくし、法人格の表記をそろえる）。"""
    s = nfkc(name)
    s = re.sub(r"\s+", "", s)
    s = s.replace("(株)", "株式会社").replace("(有)", "有限会社").replace("(同)", "合同会社")
    return s


def invoice_no_key(number: str | None) -> str:
    """重複判定用に請求番号をそろえる（全角→半角、ハイフンの種類、大文字）。"""
    s = nfkc(number).upper()
    s = re.sub(r"[‐-‒–—―ー−]", "-", s)
    return re.sub(r"\s+", "", s)


def parse_amount(value) -> int | None:
    """「¥33,000」「１１０,０００円」などを整数にする。空欄・読めないものは None（ゼロにはしない）。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    s = nfkc(value)
    s = s.replace("¥", "").replace("円", "").replace(",", "").replace(" ", "")
    if not re.fullmatch(r"-?\d+", s):
        return None
    return int(s)


def parse_date(value: str | None) -> date | None:
    """「2026/12/01」「2026-12-01」「2026年12月1日」「令和8年12月5日」を日付にする。読めなければ None。"""
    s = nfkc(value)
    if not s:
        return None
    m = re.fullmatch(r"(令和|平成)(\d+|元)年(\d{1,2})月(\d{1,2})日", s)
    if m:
        era, y, mo, d = m.groups()
        year = ERA_BASE[era] + (1 if y == "元" else int(y))
        return _safe_date(year, int(mo), int(d))
    m = re.fullmatch(r"(\d{4})[/\-.年](\d{1,2})[/\-.月](\d{1,2})日?", s)
    if m:
        return _safe_date(*(int(x) for x in m.groups()))
    return None


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None
