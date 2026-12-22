"""CSVと検算結果を書き出す。"""

from __future__ import annotations

import csv
from pathlib import Path

from .review import Row

OK_HEADER = ["取引先", "請求番号", "請求日", "税込合計額", "元ファイル"]
REVIEW_HEADER = ["取引先", "請求番号", "請求日", "税込合計額", "元ファイル", "確認理由"]


def write_outputs(rows: list[Row], out_dir: Path, usage: dict | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ok = [r for r in rows if r.status == "ok"]
    review = [r for r in rows if r.status == "review"]

    # Excelで開いても文字化けしないよう、BOM付きUTF-8で書く
    with open(out_dir / "ok.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(OK_HEADER)
        for r in ok:
            w.writerow([r.vendor, r.invoice_no, r.invoice_date, r.total, r.source_file])

    with open(out_dir / "review.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(REVIEW_HEADER)
        for r in review:
            w.writerow([r.vendor, r.invoice_no, r.invoice_date,
                        "" if r.total is None else r.total, r.source_file, " / ".join(r.reasons)])

    ok_total = sum(r.total for r in ok)
    summary = {
        "files": len(rows),
        "ok_count": len(ok),
        "review_count": len(review),
        "ok_total": ok_total,
        "count_check": len(ok) + len(review) == len(rows),
    }

    # 検算：CSVを読み直して、件数と合計が一致するかを確かめる
    with open(out_dir / "ok.csv", encoding="utf-8-sig") as f:
        reread = list(csv.DictReader(f))
    summary["reread_ok_count"] = len(reread)
    summary["reread_ok_total"] = sum(int(r["税込合計額"]) for r in reread)
    summary["total_check"] = summary["reread_ok_total"] == ok_total and len(reread) == len(ok)

    lines = [
        "検算結果",
        f"読み込んだPDF：{summary['files']}件",
        f"そのまま転記できる行（ok.csv）：{summary['ok_count']}件",
        f"確認が必要な行（review.csv）：{summary['review_count']}件",
        f"件数の一致（ok＋確認＝PDFの数）：{'OK' if summary['count_check'] else 'NG'}",
        f"ok.csv の税込合計：{ok_total:,}円",
        f"ok.csv を読み直した合計：{summary['reread_ok_total']:,}円（{'一致' if summary['total_check'] else '不一致'}）",
        "※確認が必要な行の金額は、合計に含めていません。",
    ]
    if usage:
        lines += [
            "",
            "APIの利用量",
            f"モデル：{usage['model']}",
            f"入力トークン：{usage['input_tokens']:,} ／ 出力トークン：{usage['output_tokens']:,}",
            "※費用は、利用したモデルの最新の料金表に上のトークン数を当てはめて計算してください。",
        ]
    (out_dir / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary
