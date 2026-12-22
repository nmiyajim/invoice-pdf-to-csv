"""請求書のテキストから4項目を取り出す部分。

- LLMExtractor : Claude・OpenAI・Gemini の API を使う（本番用）
- RegexExtractor: APIを使わない簡易版（動作確認・デモ用。決まった書式の請求書だけ読める）

どちらも同じ形の結果（Extraction）を返すので、後ろの確認・CSV出力は共通で使えます。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

FIELDS = ("vendor", "invoice_no", "invoice_date", "total")


@dataclass
class Extraction:
    vendor: str | None = None        # 取引先（請求書の発行元）
    invoice_no: str | None = None    # 請求番号
    invoice_date: str | None = None  # 請求日（書いてあるままの文字列）
    total: str | None = None         # 税込合計額（書いてあるままの文字列。空欄は None）
    input_tokens: int = 0
    output_tokens: int = 0
    raw: dict = field(default_factory=dict)


# ---------------------------------------------------------------- LLM

SYSTEM_PROMPT = """あなたは請求書の転記担当です。渡された請求書のテキストから、次の4項目を取り出してJSONだけを返してください。

{"vendor": 請求書の発行元（請求してきた会社）の名前,
 "invoice_no": 請求番号,
 "invoice_date": 請求日（書いてあるとおりの表記）,
 "total": 税込の請求合計額（書いてあるとおりの表記）}

ルール：
- テキストに書いていない項目は null にする。推測で埋めない。
- 合計額が空欄・「別途」などで数字がないときは、0 ではなく null にする。
- 宛先（「御中」が付いている会社）は vendor にしない。
- 小計や品目の金額ではなく、税込の請求合計額を選ぶ。
- JSON以外の文章は書かない。"""


class LLMExtractor:
    """Claude（anthropic）・OpenAI・Gemini の API で4項目を取り出す。

    APIキーはコードに書かず、環境変数で渡す：
      ANTHROPIC_API_KEY / OPENAI_API_KEY / GEMINI_API_KEY
    モデル名は INVOICE_LLM_MODEL で変更できる。
    """

    DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5", "openai": "gpt-4.1-mini",
                      "gemini": "gemini-3.5-flash-lite"}
    KEY_NAMES = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY",
                 "gemini": "GEMINI_API_KEY"}

    def __init__(self, provider: str, model: str | None = None):
        if provider not in self.DEFAULT_MODELS:
            raise ValueError(f"provider は anthropic・openai・gemini のどれかです: {provider}")
        self.provider = provider
        self.model = model or os.environ.get("INVOICE_LLM_MODEL") or self.DEFAULT_MODELS[provider]
        key_name = self.KEY_NAMES[provider]
        if not os.environ.get(key_name):
            raise RuntimeError(f"環境変数 {key_name} が設定されていません（.env.example を参照）")
        if provider == "anthropic":
            import anthropic
            self._client = anthropic.Anthropic()
        elif provider == "openai":
            import openai
            self._client = openai.OpenAI()
        else:
            from google import genai
            self._client = genai.Client(api_key=os.environ[key_name])

    def extract(self, text: str) -> Extraction:
        if self.provider == "anthropic":
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=400,
                temperature=0,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": text}],
            )
            content = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            usage_in, usage_out = resp.usage.input_tokens, resp.usage.output_tokens
        elif self.provider == "gemini":
            from google.genai import types
            resp = self._client.models.generate_content(
                model=self.model,
                contents=text,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0,
                    response_mime_type="application/json",
                ),
            )
            content = resp.text or ""
            meta = resp.usage_metadata
            usage_in = (meta.prompt_token_count or 0) if meta else 0
            usage_out = (meta.candidates_token_count or 0) if meta else 0
        else:
            resp = self._client.chat.completions.create(
                model=self.model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": text}],
            )
            content = resp.choices[0].message.content or ""
            usage_in, usage_out = resp.usage.prompt_tokens, resp.usage.completion_tokens

        data = _parse_json(content)
        return Extraction(
            vendor=_str_or_none(data.get("vendor")),
            invoice_no=_str_or_none(data.get("invoice_no")),
            invoice_date=_str_or_none(data.get("invoice_date")),
            total=_str_or_none(data.get("total")),
            input_tokens=usage_in,
            output_tokens=usage_out,
            raw=data,
        )


def _parse_json(content: str) -> dict:
    """```json ... ``` で囲まれていても読めるようにする。読めなければ空（＝全項目が確認対象）。"""
    m = re.search(r"\{.*\}", content, re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _str_or_none(value) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


# ---------------------------------------------------------------- 正規表現（APIなし）

class RegexExtractor:
    """APIを使わずに、決まった書式（「請求番号：」「発行元：」など）の請求書だけを読む簡易版。"""

    PATTERNS = {
        "vendor": r"発行元[:：]\s*(.+)",
        "invoice_no": r"請求番号[:：]\s*(.+)",
        "invoice_date": r"請求日[:：]\s*(.+)",
    }

    def extract(self, text: str) -> Extraction:
        found = {}
        for key, pattern in self.PATTERNS.items():
            m = re.search(pattern, text)
            found[key] = m.group(1).strip() if m else None
        found["total"] = _find_total(text)
        return Extraction(**found, raw=dict(found))


def _find_total(text: str) -> str | None:
    """「ご請求金額（税込）」の次の行が金額ならそれを返す。空欄なら None。"""
    lines = [ln.strip() for ln in text.splitlines()]
    for i, line in enumerate(lines):
        if re.search(r"(ご請求金額|請求金額|合計金額)", line):
            same = re.search(r"[¥￥][\d０-９,，]+", line)
            if same:
                return same.group(0)
            if i + 1 < len(lines) and re.fullmatch(r"[¥￥]?[\d０-９,，]+円?", lines[i + 1]):
                return lines[i + 1]
            return None
    return None
