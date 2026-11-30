"""Tests for the SQL tool wiring: guard before every run, error dicts, KPI fallback. No model, no Spark."""
from modules.agents.adapters import make_tools

VALID_SQL = (
    "SELECT SUM(f.units_sold) AS value FROM workspace.platform.gold_fact_sales f "
    "JOIN workspace.platform.gold_dim_date d ON f.date_key = d.date_key WHERE d.year = 2023"
)


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply

    def chat(self, system, user):
        return self.reply


class FakeRun:
    def __init__(self, error=None):
        self.error = error
        self.statements = []

    def __call__(self, sql):
        self.statements.append(sql)
        if self.error:
            raise self.error
        return [{"value": 42}]


def tools(reply, run=None):
    run = run or FakeRun()
    return make_tools(run, retriever=None, llm=FakeLLM(reply)), run


def test_valid_sql_runs_once_and_returns_rows():
    t, run = tools(VALID_SQL)
    result = t["sql"]("How many cars did we sell in 2023?")
    assert result == {"rows": [{"value": 42}], "sql": VALID_SQL}
    assert run.statements == [VALID_SQL]


def test_write_statement_is_blocked_before_run():
    t, run = tools("DROP TABLE workspace.platform.gold_fact_sales")
    result = t["sql"]("Delete all sales")
    assert result["error"] == "no_sql"  # no SELECT, so extract_sql returns ""
    assert run.statements == []


def test_select_on_unlisted_table_is_blocked_by_guard():
    bad = "SELECT * FROM workspace.platform.gold_bronze_raw"
    t, run = tools(bad)
    result = t["sql"]("Show raw data")
    assert result["error"] == "guard"
    assert result["sql"] == bad
    assert run.statements == []


def test_refusal_reply_gives_no_sql_error_and_no_run():
    t, run = tools("CANNOT_ANSWER")
    result = t["sql"]("What was the margin per car in 2023?")
    assert result["error"] == "no_sql"
    assert run.statements == []


def test_spark_error_is_returned_not_raised():
    t, _ = tools(VALID_SQL, run=FakeRun(error=RuntimeError("UNRESOLVED_COLUMN: x")))
    result = t["sql"]("How many cars did we sell in 2023?")
    assert result["error"] == "spark"
    assert "UNRESOLVED_COLUMN" in result["message"]


def test_kpi_falls_back_to_sql_when_no_pattern_matches():
    t, run = tools(VALID_SQL)
    result = t["kpi"]("zzz qqq 2023")  # no KPI pattern matches
    assert result == {"rows": [{"value": 42}], "sql": VALID_SQL}
    assert run.statements == [VALID_SQL]


def test_kpi_with_catalog_match_does_not_call_llm():
    class ExplodingLLM:
        def chat(self, system, user):
            raise AssertionError("LLM must not be called for a catalog KPI")

    run = FakeRun()
    t = make_tools(run, retriever=None, llm=ExplodingLLM())
    t["kpi"]("What was the revenue in 2024?")
    assert len(run.statements) == 1
    assert "d.year = 2024" in run.statements[0]


def test_city_question_goes_to_sql_route_not_catalog():
    t, run = tools(VALID_SQL)
    result = t["kpi"]("How many units were sold in Montreal in 2023?")
    assert "error" not in result
    assert result["sql"] == VALID_SQL
    assert len(run.statements) == 1


def test_city_match_ignores_case_and_accents():
    t, run = tools(VALID_SQL)
    result = t["kpi"]("Revenue in levis in 2023?")
    assert "error" not in result
    assert len(run.statements) == 1


class SeqLLM:
    """Returns the replies in order and records every user prompt."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def chat(self, system, user):
        self.prompts.append(user)
        return self.replies.pop(0)


def test_guard_rejection_is_retried_once_with_reason():
    with_cte = "WITH x AS (SELECT 1) SELECT * FROM x"
    llm = SeqLLM([with_cte, VALID_SQL])
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=llm)
    result = t["sql"]("How many cars did we sell in 2023?")
    assert result == {"rows": [{"value": 42}], "sql": VALID_SQL}
    assert len(llm.prompts) == 2
    assert "rejected" in llm.prompts[1]
    assert run.statements == [VALID_SQL]


def test_guard_rejection_twice_returns_guard_error_without_run():
    with_cte = "WITH x AS (SELECT 1) SELECT * FROM x"
    llm = SeqLLM([with_cte, with_cte])
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=llm)
    result = t["sql"]("How many cars did we sell in 2023?")
    assert result["error"] == "guard"
    assert result["sql"]  # a statement is returned, extract_sql may cut the WITH part
    assert len(llm.prompts) == 2
    assert run.statements == []


def test_prompt_has_city_join_path():
    from modules.agents.sql_gen import SYSTEM_PROMPT

    assert "dl.location_key = l.location_key" in SYSTEM_PROMPT
    assert "Never join f.dealer_key to l.location_key" in SYSTEM_PROMPT