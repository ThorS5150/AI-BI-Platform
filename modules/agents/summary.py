"""Short text answer from the numeric tool results, written by the chosen LLM.

The model gets the results as data and may only repeat them. Every number in its text is
checked against the results and the question. Numbers that are not there are returned as
unverified, so the page can warn about them. A text in another script (e.g. Chinese) is
dropped. Text answers from the RAG tool are not summarized: they already are the answer.
The tables and the SQL stay the source of truth.
"""
import json
import re

MAX_RESULT_CHARS = 4000

SUMMARY_SYSTEM = """You write a short answer (at most 3 sentences) to a question about car sales.
Use ONLY the tool results given as JSON. Rules:
- Use only numbers that appear in the results. Do not calculate, round or convert.
- If the results do not answer the question, say so in one sentence.
- Do not mention SQL or tool names.
- Each result may have "filters": the conditions the query applied (city, year, model). Use them to say
  which city, year or model the numbers are for. If a condition the question asks for is not in the
  filters, say so in one sentence.
- Answer in the language of the question (English, German or French).
"""

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
# The WHERE part of a statement, up to GROUP BY, ORDER BY or LIMIT. Only this part is passed on.
WHERE_RE = re.compile(r"\bWHERE\b(.*?)(?=\bGROUP BY\b|\bORDER BY\b|\bLIMIT\b|$)", re.IGNORECASE | re.DOTALL)
# Scripts other than Latin: Cyrillic, Arabic, Japanese kana, CJK ideographs, Hangul.
FOREIGN_SCRIPT = re.compile(r"[Ѐ-ӿ؀-ۿ぀-ヿ一-鿿가-힯]")


def should_summarize(results: list[dict]) -> bool:
    """Only for numeric results. A text answer from the RAG tool is already the answer."""
    if not results or any("text" in item for item in results):
        return False
    return any("rows" in item for item in results)


def _without_sql(results: list[dict]) -> list[dict]:
    return [{k: v for k, v in item.items() if k != "sql"} for item in results]


def _for_model(results: list[dict]) -> list[dict]:
    """Results without the SQL, plus the WHERE conditions of each statement as 'filters'."""
    out = []
    for item in results:
        clean = {k: v for k, v in item.items() if k != "sql"}
        match = WHERE_RE.search(item.get("sql") or "")
        if match:
            clean["filters"] = " ".join(match.group(1).split())
        out.append(clean)
    return out


def _numbers_of_value(value) -> list[str]:
    """All numbers in a result, as text. Floats keep their shortest round-trip form."""
    if isinstance(value, bool):
        return []
    if isinstance(value, (int, float)):
        return [str(value)]
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers_of_value(v)]
    if isinstance(value, (list, tuple)):
        return [n for v in value for n in _numbers_of_value(v)]
    if isinstance(value, str):
        return NUMBER_RE.findall(value)
    return []


def canon(token: str) -> str:
    """Digits only. '162,430', '162.430' and '162430' all become '162430'."""
    return re.sub(r"[.,]", "", token)


def unverified_numbers(text: str, question: str, results: list[dict]) -> list[str]:
    """Numbers in `text` that are neither in the question nor in the results. Order kept, no repeats."""
    allowed = {canon(n) for n in NUMBER_RE.findall(question)}
    for item in _without_sql(results):
        allowed.update(canon(n) for n in _numbers_of_value(item))
    missing = []
    for token in NUMBER_RE.findall(text):
        if canon(token) not in allowed and token not in missing:
            missing.append(token)
    return missing


def summarize(llm, question: str, results: list[dict]) -> dict:
    """Ask the model for a short text.

    Returns {"text", "language_ok", "unverified_numbers"}. text is None if the model
    answered in another script.
    """
    payload = json.dumps(_for_model(results), ensure_ascii=False, default=str)[:MAX_RESULT_CHARS]
    user = f"Question: {question}\n\nTool results (JSON):\n{payload}"
    text = llm.chat(SUMMARY_SYSTEM, user).strip()
    language_ok = not FOREIGN_SCRIPT.search(text)
    return {
        "text": text if language_ok else None,
        "language_ok": language_ok,
        "unverified_numbers": unverified_numbers(text, question, results),
    }