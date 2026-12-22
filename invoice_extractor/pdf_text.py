"""文字を選択できるPDFからテキストを取り出す（画像のOCRは対象外）。"""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader


def read_text(path: Path) -> str:
    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(pages).strip()
