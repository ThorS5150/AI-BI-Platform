"""Summary check: numbers from results or question only, no foreign script, no summary for RAG text. No network."""
from modules.agents.summary import should_summarize, summarize, unverified_numbers

RESULTS = [
    {"tool": "kpi", "rows": [{"value": 162430}], "sql": "SELECT SUM(f.units_sold) FROM t WHERE d.year = 2023"},
    {"tool": "kpi", "rows": [{"value": 0.4176}]},
]


def test_number_from_results_passes():
    assert unverified_numbers("In 2023 wurden 162430 Einheiten verkauft.", "Units 2023?", RESULTS) == []


def test_german_thousand_separator_is_accepted():
    assert unverified_numbers("Es sind 162.430 Einheiten.", "Units?", RESULTS) == []


def test_number_from_question_is_accepted():
    assert unverified_numbers("Im Jahr 2023 gab es 162430 Einheiten.", "Units in 2023?", RESULTS) == []


def test_invented_number_is_flagged():
    assert unverified_numbers("Es waren 999 Einheiten.", "Units?", RESULTS) == ["999"]


def test_rounded_number_is_flagged():
    # The model must not round, so 0.42 is reported, not accepted.
    assert unverified_numbers("Die Rate ist 0.42.", "Rate?", RESULTS) == ["0.42"]


def test_sql_text_is_not_a_source_for_numbers():
    # 2023 is in the SQL only, not in the question or the rows.
    assert unverified_numbers("Im Jahr 2023 ...", "Units?", RESULTS) == ["2023"]


def test_rag_text_result_is_not_summarized():
    rag = [{"tool": "rag", "text": "Yes, up to 5 %.", "found": True, "sources": ["01_discount_policy.md 1.2"]}]
    assert should_summarize(rag) is False


def test_numeric_results_are_summarized():
    assert should_summarize(RESULTS) is True


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply
        self.user = None

    def chat(self, system, user):
        self.user = user
        return self.reply


def test_summarize_sends_results_without_sql_and_checks_numbers():
    llm = FakeLLM("Es waren 162430 Einheiten, dazu 888.")
    out = summarize(llm, "Units in 2023?", RESULTS)
    assert "SELECT" not in llm.user
    assert out["text"].startswith("Es waren 162430")
    assert out["language_ok"] is True
    assert out["unverified_numbers"] == ["888"]


def test_summary_gets_where_filters_but_not_sql():
    results = [{
        "tool": "sql",
        "rows": [{"model": "S-Class"}],
        "sql": "SELECT m.model FROM f JOIN l ON x WHERE d.year = 2023 AND l.city = 'Montreal' GROUP BY m.model",
    }]
    llm = FakeLLM("In Montreal 2023: S-Class.")
    summarize(llm, "Which models in Montreal in 2023?", results)
    assert "l.city = 'Montreal'" in llm.user
    assert "GROUP BY" not in llm.user
    assert "SELECT" not in llm.user


def test_summary_prompt_asks_to_name_missing_filters():
    from modules.agents.summary import SUMMARY_SYSTEM

    assert "filters" in SUMMARY_SYSTEM


def test_chinese_reply_is_dropped():
    llm = FakeLLM("您可以获得折扣。标准折扣最高为5%。")
    out = summarize(llm, "Can I have a discount?", RESULTS)
    assert out["text"] is None
    assert out["language_ok"] is False