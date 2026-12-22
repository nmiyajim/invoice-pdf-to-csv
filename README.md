# 請求書PDF → CSV 抽出ツール（Python＋生成AI）

文字を選択できる請求書PDFから **取引先・請求番号・請求日・税込合計額** の4項目を取り出し、
「そのまま転記できる行」と「人が確認する行」に分けてCSVで出力する、小さなツールです。

個人制作のサンプルです。同梱の請求書PDF（4枚）は、動作確認用に作った **架空のもの** です。

## できること

- PDFからテキストを取り出し、生成AI（Claude・OpenAI・Gemini のどれか）で4項目を読み取る
- AIの結果をそのまま信じず、プログラム側で機械的にチェックする
  - 金額が空欄のものは **0にせず**「確認」に回す
  - 取り出した金額・請求番号が **本当にPDFの本文に書いてあるか** を照らし合わせる（AIの書き間違い対策）
  - **取引先＋請求番号** が同じもの（再送など）は、2件目以降を「確認」に回し、合計に入れない
  - 全角数字・和暦（令和8年12月5日など）・「(株)」などの表記ゆれをそろえる
- どの元ファイルの、どんな理由で確認が必要なのかを `review.csv` に残す
- 件数と合計額の **検算結果**（`summary.txt`）を出す。CSVを読み直して合計が一致するかも確認する
- APIキーはコードに書かず、環境変数（`.env`）で設定する
- API を使わない簡易版（`--provider none`）でも、決まった書式の請求書なら動作を確認できる

画像のPDF（スキャン）のOCR、会計ソフトとの連携は対象外です。

## 使い方（Mac）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# APIを使わない簡易版で、同梱の架空の請求書4枚を読む
python -m invoice_extractor samples/pdf --out output

# 生成AIを使う場合（.env.example を .env にコピーしてキーを入れる）
cp .env.example .env
python -m invoice_extractor samples/pdf --out output --provider anthropic   # Claude
python -m invoice_extractor samples/pdf --out output --provider openai      # OpenAI
python -m invoice_extractor samples/pdf --out output --provider gemini      # Gemini
```

### 無料で試すなら（Gemini）

Google AI Studio（https://aistudio.google.com/ ）で Gemini の APIキーを作り、`.env` の `GEMINI_API_KEY=` に入れてください。
無料枠の条件（回数の上限や、送った内容の扱い）は Google の規約で確認してください。
**無料枠では、送った内容がサービス改善に使われる場合があります。本物の請求書ではなく、同梱の架空の請求書で試してください。**

動作確認（2026年12月22日）：Gemini（`gemini-3.5-flash-lite`、無料枠）で同梱の架空の請求書4枚を読み、
APIを使わない簡易版と同じ結果（転記OK 2件・要確認 2件・合計143,000円）になることを確かめました。
このときの利用量は、4枚で入力1,258トークン・出力212トークンでした。
Claude・OpenAI の部分は、返答を模したテストでの確認のみです。

モデルは `--model` か、`.env` の `INVOICE_LLM_MODEL` で変えられます。
API を使ったときは、`summary.txt` に入力・出力のトークン数を書き出すので、
利用したモデルの料金表に当てはめると実行時の費用の目安が分かります。

## 出力の例（同梱の4枚を読んだ結果）

`ok.csv`（そのまま転記できる行）

| 取引先 | 請求番号 | 請求日 | 税込合計額 | 元ファイル |
|---|---|---|---|---|
| ことり文具株式会社 | INV-2026-0101 | 2026-12-01 | 33000 | invoice_01_kotori.pdf |
| みなと印刷合同会社 | MP-123 | 2026-12-05 | 110000 | invoice_02_minato.pdf |

`review.csv`（人が確認する行）

| 取引先 | 請求番号 | 請求日 | 税込合計額 | 元ファイル | 確認理由 |
|---|---|---|---|---|---|
| ほしぞら運送株式会社 | HZ-7788 | 2026-12-10 | | invoice_03_hoshizora.pdf | 金額が空欄 |
| ことり文具 株式会社 | INV-2026-0101 | 2026-12-01 | 33000 | invoice_04_kotori_resend.pdf | 重複（invoice_01_kotori.pdf と同じ取引先・請求番号） |

`summary.txt`（検算結果）

```
読み込んだPDF：4件
そのまま転記できる行（ok.csv）：2件
確認が必要な行（review.csv）：2件
件数の一致（ok＋確認＝PDFの数）：OK
ok.csv の税込合計：143,000円
ok.csv を読み直した合計：143,000円（一致）
```

同梱の4枚は、次のケースを確かめるために作っています。

| ファイル | 確かめたいこと |
|---|---|
| invoice_01_kotori.pdf | ふつうの請求書 |
| invoice_02_minato.pdf | 全角の数字・和暦の日付 |
| invoice_03_hoshizora.pdf | 合計金額が空欄 → 0にせず確認へ |
| invoice_04_kotori_resend.pdf | 1枚目の再送（社名に空白あり）→ 重複として確認へ |

## しくみ

```
PDF ──(pypdf)──> テキスト ──(Claude / OpenAI / Gemini)──> 4項目のJSON
                                     │
                     プログラムでチェック（空欄・本文との照合・重複・日付と金額の形式）
                                     │
                      ok.csv ／ review.csv ／ summary.txt（検算）
```

| ファイル | 役割 |
|---|---|
| `invoice_extractor/pdf_text.py` | PDFからテキストを取り出す |
| `invoice_extractor/extractors.py` | 生成AI（Claude・OpenAI・Gemini）で4項目を取り出す（APIなしの簡易版も） |
| `invoice_extractor/normalize.py` | 全角・和暦・法人格などの表記ゆれをそろえる |
| `invoice_extractor/review.py` | ok と確認に分けるルール |
| `invoice_extractor/writer.py` | CSVと検算結果の書き出し |
| `samples/make_samples.py` | 架空の請求書PDFを作り直すスクリプト |

## テスト

```bash
python -m pytest -q
```

金額の空欄、AIが0や本文にない金額を返した場合、重複、和暦、全角などを確かめるテストがあります。
APIを呼ぶ部分は、返答を模したもので確認しています（テストの実行にAPIキーは不要です）。

## 作った人

宮島（Webエンジニア。Python・TypeScript・React）
制作物の一覧：https://nmiyajim.github.io/
