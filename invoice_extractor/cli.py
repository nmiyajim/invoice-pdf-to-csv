"""コマンドラインの入口。

例：
  python -m invoice_extractor samples/pdf --out output                    # APIなし（簡易版）
  python -m invoice_extractor samples/pdf --out output --provider anthropic
  python -m invoice_extractor samples/pdf --out output --provider openai
  python -m invoice_extractor samples/pdf --out output --provider gemini     # 無料枠あり
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .extractors import LLMExtractor, RegexExtractor
from .pdf_text import read_text
from .review import build_rows
from .writer import write_outputs


def load_dotenv(path: Path = Path(".env")) -> None:
    """.env があれば読み込む（外部ライブラリなしの簡易版。既に設定済みの環境変数は上書きしない）。"""
    import os
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="請求書PDFから4項目を取り出し、CSVに分けて出力します")
    p.add_argument("input_dir", type=Path, help="PDFを入れたフォルダ")
    p.add_argument("--out", type=Path, default=Path("output"), help="出力先フォルダ（既定: output）")
    p.add_argument("--provider", choices=["none", "anthropic", "openai", "gemini"], default="none",
                   help="none=APIを使わない簡易版 / anthropic=Claude / openai=OpenAI / gemini=Gemini")
    p.add_argument("--model", default=None, help="モデル名（省略時は INVOICE_LLM_MODEL か既定値）")
    args = p.parse_args(argv)

    load_dotenv()
    pdfs = sorted(args.input_dir.glob("*.pdf"))
    if not pdfs:
        print(f"{args.input_dir} にPDFがありません", file=sys.stderr)
        return 1

    if args.provider == "none":
        extractor = RegexExtractor()
    else:
        try:
            extractor = LLMExtractor(args.provider, args.model)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1

    items = []
    usage = {"input_tokens": 0, "output_tokens": 0}
    for pdf in pdfs:
        text = read_text(pdf)
        ex = extractor.extract(text) if text else RegexExtractor().extract("")
        usage["input_tokens"] += ex.input_tokens
        usage["output_tokens"] += ex.output_tokens
        items.append((pdf.name, text, ex))
        print(f"読み込み: {pdf.name}")

    rows = build_rows(items)
    usage_info = None
    if isinstance(extractor, LLMExtractor):
        usage_info = {**usage, "model": extractor.model}
    summary = write_outputs(rows, args.out, usage_info)
    print((args.out / "summary.txt").read_text(encoding="utf-8"))
    return 0 if summary["count_check"] and summary["total_check"] else 2
