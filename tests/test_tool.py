from pathlib import Path
from types import SimpleNamespace

import pytest

from invoice_extractor.cli import main
from invoice_extractor.extractors import Extraction, LLMExtractor, _parse_json
from invoice_extractor.normalize import invoice_no_key, parse_amount, parse_date, vendor_key
from invoice_extractor.review import build_rows

SAMPLES = Path(__file__).resolve().parents[1] / "samples" / "pdf"
TEXT = "請求番号：INV-1\n請求日：2026/12/01\n発行元：ことり文具株式会社\nご請求金額（税込）\n¥33,000"


# ---------- 表記ゆれ

@pytest.mark.parametrize("value, expected", [
    ("¥33,000", 33000), ("¥１１０,０００", 110000), ("5,000円", 5000), (33000, 33000),
    (None, None), ("", None), ("別途ご連絡", None),
])
def test_parse_amount(value, expected):
    assert parse_amount(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("2026/12/01", "2026-12-01"), ("2026年12月1日", "2026-12-01"),
    ("令和8年12月5日", "2026-12-05"), ("令和元年5月1日", "2019-05-01"),
    ("2026/13/01", None), ("", None),
])
def test_parse_date(value, expected):
    d = parse_date(value)
    assert (d.isoformat() if d else None) == expected


def test_keys_absorb_variants():
    assert vendor_key("ことり文具 株式会社") == vendor_key("ことり文具株式会社")
    assert vendor_key("(株)ことり文具") == vendor_key("株式会社ことり文具")
    assert invoice_no_key("ＭＰ－１２３") == "MP-123"


# ---------- 確認ルール

def ex(**kw):
    base = dict(vendor="ことり文具株式会社", invoice_no="INV-1", invoice_date="2026/12/01", total="¥33,000")
    base.update(kw)
    return Extraction(**base)


def test_ok_row():
    [row] = build_rows([("a.pdf", TEXT, ex())])
    assert row.status == "ok" and row.total == 33000 and row.reasons == []


def test_blank_amount_goes_to_review_not_zero():
    [row] = build_rows([("a.pdf", TEXT, ex(total=None))])
    assert row.status == "review" and row.total is None and "金額が空欄" in row.reasons


def test_zero_amount_from_ai_goes_to_review():
    [row] = build_rows([("a.pdf", TEXT, ex(total="0"))])
    assert row.status == "review"


def test_amount_not_in_text_goes_to_review():
    [row] = build_rows([("a.pdf", TEXT, ex(total="¥34,000"))])
    assert "金額が本文に見つからない" in row.reasons


def test_duplicate_is_flagged_once():
    rows = build_rows([("a.pdf", TEXT, ex()), ("b.pdf", TEXT, ex(vendor="ことり文具 株式会社"))])
    assert [r.status for r in rows] == ["ok", "review"]
    assert "a.pdf" in rows[1].reasons[0]


def test_empty_text_goes_to_review():
    [row] = build_rows([("scan.pdf", "", Extraction())])
    assert row.status == "review"
    assert any("画像" in r for r in row.reasons)


# ---------- LLMの返答の読み取り（APIは呼ばず、返答を模したもので確認）

def test_parse_json_with_code_fence():
    assert _parse_json('```json\n{"vendor": "A", "total": null}\n```') == {"vendor": "A", "total": None}
    assert _parse_json("JSONが返ってこなかった") == {}


def test_llm_extractor_with_fake_client(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    extractor = LLMExtractor("anthropic", model="test-model")

    class FakeMessages:
        def create(self, **kwargs):
            assert kwargs["model"] == "test-model"
            body = '{"vendor": "ことり文具株式会社", "invoice_no": "INV-1", "invoice_date": "2026/12/01", "total": null}'
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=body)],
                                   usage=SimpleNamespace(input_tokens=120, output_tokens=30))

    extractor._client = SimpleNamespace(messages=FakeMessages())
    result = extractor.extract(TEXT)
    assert result.total is None and result.input_tokens == 120
    [row] = build_rows([("a.pdf", TEXT, result)])
    assert row.status == "review"


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        LLMExtractor("openai")


# ---------- サンプル4枚での通し確認（APIなしの簡易版）

def test_end_to_end_samples(tmp_path):
    assert main([str(SAMPLES), "--out", str(tmp_path)]) == 0
    ok = (tmp_path / "ok.csv").read_text(encoding="utf-8-sig").splitlines()
    review = (tmp_path / "review.csv").read_text(encoding="utf-8-sig")
    assert len(ok) == 3  # 見出し＋2件
    assert "金額が空欄" in review and "重複" in review
    assert "143,000円" in (tmp_path / "summary.txt").read_text(encoding="utf-8")


def test_gemini_extractor_with_fake_client(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    extractor = LLMExtractor("gemini", model="test-gemini")

    class FakeModels:
        def generate_content(self, **kwargs):
            assert kwargs["model"] == "test-gemini"
            assert kwargs["config"].response_mime_type == "application/json"
            body = '{"vendor": "ことり文具株式会社", "invoice_no": "INV-1", "invoice_date": "2026/12/01", "total": "¥33,000"}'
            return SimpleNamespace(text=body, usage_metadata=SimpleNamespace(
                prompt_token_count=150, candidates_token_count=40))

    extractor._client = SimpleNamespace(models=FakeModels())
    result = extractor.extract(TEXT)
    assert result.total == "¥33,000" and result.output_tokens == 40
    [row] = build_rows([("a.pdf", TEXT, result)])
    assert row.status == "ok"


def test_openai_extractor_with_fake_client(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    extractor = LLMExtractor("openai", model="test-openai")

    class FakeCompletions:
        def create(self, **kwargs):
            body = '{"vendor": "ことり文具株式会社", "invoice_no": "INV-1", "invoice_date": "2026/12/01", "total": "0"}'
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=body))],
                                   usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20))

    extractor._client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    [row] = build_rows([("a.pdf", TEXT, extractor.extract(TEXT))])
    assert row.status == "review"  # AIが空欄を0と返しても確認へ回る
