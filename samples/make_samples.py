"""検証用の架空の請求書PDFを4枚つくるスクリプト。

ここに出てくる会社名・番号・金額はすべて架空です。
実行: python samples/make_samples.py
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent / "pdf"
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
]


def register_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            pdfmetrics.registerFont(TTFont("JP", path))
            return "JP"
    raise SystemExit("日本語のTTFフォントが見つかりません。FONT_CANDIDATES にパスを追加してください。")


def draw_invoice(path: Path, font: str, *, to: str, issuer: str, number: str,
                 date: str, items: list[tuple[str, str]], total: str) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont(font, 22)
    c.drawString(250, h - 70, "請求書")
    c.setFont(font, 11)
    c.drawString(50, h - 120, f"{to} 御中")
    c.drawString(350, h - 120, f"請求番号：{number}")
    c.drawString(350, h - 138, f"請求日：{date}")
    c.drawString(350, h - 170, f"発行元：{issuer}")
    c.drawString(350, h - 188, "登録番号：T0000000000000（架空）")

    y = h - 250
    c.drawString(50, y, "品目")
    c.drawString(400, y, "金額")
    c.line(50, y - 6, 540, y - 6)
    for name, amount in items:
        y -= 22
        c.drawString(50, y, name)
        c.drawString(400, y, amount)
    y -= 40
    c.setFont(font, 14)
    c.drawString(50, y, "ご請求金額（税込）")
    c.drawString(400, y, total)
    c.setFont(font, 9)
    c.drawString(50, 60, "※この請求書は動作確認用の架空のものです。")
    c.save()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    font = register_font()
    to = "株式会社サンプル商事"

    # 1. ふつうの請求書
    draw_invoice(OUT / "invoice_01_kotori.pdf", font, to=to,
                 issuer="ことり文具株式会社", number="INV-2026-0101", date="2026/12/01",
                 items=[("コピー用紙 A4 10箱", "¥25,000"), ("ボールペン 50本", "¥5,000"),
                        ("消費税（10%）", "¥3,000")],
                 total="¥33,000")
    # 2. 全角の数字・和暦の日付
    draw_invoice(OUT / "invoice_02_minato.pdf", font, to=to,
                 issuer="みなと印刷合同会社", number="ＭＰ－１２３", date="令和8年12月5日",
                 items=[("チラシ印刷 5,000部", "¥１００,０００"), ("消費税（10%）", "¥１０,０００")],
                 total="¥１１０,０００")
    # 3. 合計金額が空欄（ゼロにせず「確認」に回すべきもの）
    draw_invoice(OUT / "invoice_03_hoshizora.pdf", font, to=to,
                 issuer="ほしぞら運送株式会社", number="HZ-7788", date="2026/12/10",
                 items=[("配送料 12月分", "別途ご連絡")],
                 total="")
    # 4. 1枚目と同じ請求書の再送（二重計上しないべきもの）
    draw_invoice(OUT / "invoice_04_kotori_resend.pdf", font, to=to,
                 issuer="ことり文具 株式会社", number="INV-2026-0101", date="2026/12/01",
                 items=[("コピー用紙 A4 10箱", "¥25,000"), ("ボールペン 50本", "¥5,000"),
                        ("消費税（10%）", "¥3,000")],
                 total="¥33,000")
    print(f"{OUT} に4枚つくりました")


if __name__ == "__main__":
    main()
