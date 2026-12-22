"""取り出した結果を、そのまま転記できる行（ok）と、人が確認する行（review）に分ける。

AIの結果をそのまま信じず、ここで機械的にチェックする：
- 項目の抜け（金額の空欄はゼロにせず確認へ）
- 日付・金額が読める形か
- 取り出した金額・番号が、本当にPDFの本文に書いてあるか（AIの書き間違い対策）
- 取引先＋請求番号が同じものの重複（2件目以降は確認へ回し、合計に入れない）
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .extractors import Extraction
from .normalize import invoice_no_key, nfkc, parse_amount, parse_date, vendor_key


@dataclass
class Row:
    source_file: str
    vendor: str
    invoice_no: str
    invoice_date: str      # YYYY-MM-DD（読めなければ書いてあるまま）
    total: int | None
    status: str = "ok"     # ok / review
    reasons: list[str] = field(default_factory=list)


def _in_text(needle: str, text: str) -> bool:
    flat = re.sub(r"\s+", "", nfkc(text))
    return re.sub(r"\s+", "", nfkc(needle)) in flat


def _amount_in_text(amount: int, text: str) -> bool:
    digits = set(int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", nfkc(text)))
    return amount in digits


def build_rows(items: list[tuple[str, str, Extraction]]) -> list[Row]:
    """items: (ファイル名, PDFのテキスト, 取り出し結果) のリスト。読んだ順に判定する。"""
    rows: list[Row] = []
    seen: dict[tuple[str, str], str] = {}

    for filename, text, ex in items:
        reasons: list[str] = []

        if not text:
            reasons.append("PDFから文字を取り出せない（画像のPDFの可能性）")

        if not ex.vendor:
            reasons.append("取引先が見つからない")
        elif not _in_text(ex.vendor, text):
            reasons.append("取引先名が本文に見つからない")

        if not ex.invoice_no:
            reasons.append("請求番号が見つからない")
        elif not _in_text(ex.invoice_no, text):
            reasons.append("請求番号が本文に見つからない")

        d = parse_date(ex.invoice_date)
        if not ex.invoice_date:
            reasons.append("請求日が見つからない")
        elif d is None:
            reasons.append(f"請求日を日付として読めない（{ex.invoice_date}）")

        amount = parse_amount(ex.total)
        if ex.total is None:
            reasons.append("金額が空欄")
        elif amount is None:
            reasons.append(f"金額を数字として読めない（{ex.total}）")
        elif amount <= 0:
            reasons.append(f"金額が0以下（{amount}）")
        elif not _amount_in_text(amount, text):
            reasons.append("金額が本文に見つからない")

        if ex.vendor and ex.invoice_no:
            key = (vendor_key(ex.vendor), invoice_no_key(ex.invoice_no))
            if key in seen:
                reasons.append(f"重複（{seen[key]} と同じ取引先・請求番号）")
            else:
                seen[key] = filename

        rows.append(Row(
            source_file=filename,
            vendor=nfkc(ex.vendor),
            invoice_no=invoice_no_key(ex.invoice_no) if ex.invoice_no else "",
            invoice_date=d.isoformat() if d else nfkc(ex.invoice_date),
            total=amount,
            status="review" if reasons else "ok",
            reasons=reasons,
        ))
    return rows
