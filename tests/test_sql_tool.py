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


class ExplodingLLM:
    def chat(self, system, user):
        raise AssertionError("LLM must not be called for a city template")


def test_city_units_uses_fixed_template_not_catalog():
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=ExplodingLLM())
    result = t["kpi"]("How many units were sold in Montreal in 2023?")
    assert "error" not in result
    assert len(run.statements) == 1
    assert "l.city = 'Montreal'" in run.statements[0]
    assert "d.year = 2023" in run.statements[0]


def test_city_revenue_per_car_uses_revenue_not_final_price():
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=ExplodingLLM())
    t["kpi"]("What was the average revenue per car in Montreal in 2023?")
    stmt = run.statements[0]
    assert "SUM(f.revenue) / NULLIF(SUM(f.units_sold), 0)" in stmt
    assert "final_price" not in stmt
    assert "l.city = 'Montreal'" in stmt


def test_city_discount_is_weighted_not_averaged():
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=ExplodingLLM())
    t["kpi"]("What was the average discount per unit in Gatineau in 2023?")
    stmt = run.statements[0]
    assert "SUM(f.discount * f.units_sold) / NULLIF(SUM(f.units_sold), 0)" in stmt
    assert "AVG(" not in stmt
    assert "l.city = 'Gatineau'" in stmt


def test_city_lead_rate_uses_test_drives_over_leads():
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=ExplodingLLM())
    t["kpi"]("What is the lead to test drive rate in Laval in 2023?")
    stmt = run.statements[0]
    assert "SUM(f.test_drives_booked) / NULLIF(SUM(f.online_leads), 0)" in stmt
    assert "l.city = 'Laval'" in stmt


def test_city_kpi_without_template_uses_llm_route():
    t, run = tools(VALID_SQL)
    result = t["kpi"]("What was the zero sales share in Laval in 2023?")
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


def test_french_ventes_means_units_not_revenue():
    from modules.agents.adapters import kpi_from_question

    assert kpi_from_question("Quel était le total des ventes en 2022 ?") == ("units_sold", 2022)


def test_prompt_has_team_definitions_for_deals_and_units():
    from modules.agents.sql_gen import SYSTEM_PROMPT

    assert "Deals closed (Abschlüsse) = SUM(f.units_sold)" in SYSTEM_PROMPT
    assert "Sales in units (ventes, when they mean cars) = SUM(f.units_sold)" in SYSTEM_PROMPT


def test_prompt_refuses_gross_take_and_earnings():
    from modules.agents.sql_gen import SYSTEM_PROMPT

    assert "Gross take per vehicle (Bruttoertrag pro Fahrzeug) is not defined" in SYSTEM_PROMPT
    assert "margin, cost, profit or earnings" in SYSTEM_PROMPT
    assert "Earnings (Ertrag) = SUM(f.final_price)" not in SYSTEM_PROMPT


def test_prompt_defines_conversion_from_test_drives_and_leads():
    from modules.agents.sql_gen import SYSTEM_PROMPT

    assert "SUM(f.test_drives_booked) / NULLIF(SUM(f.online_leads), 0)" in SYSTEM_PROMPT


def test_prompt_has_city_join_path():
    from modules.agents.sql_gen import SYSTEM_PROMPT

    assert "dl.location_key = l.location_key" in SYSTEM_PROMPT
    assert "Never join f.dealer_key to l.location_key" in SYSTEM_PROMPT


def test_prompt_has_entity_count_rules():
    from modules.agents.sql_gen import SYSTEM_PROMPT

    assert "COUNT(DISTINCT m.model)" in SYSTEM_PROMPT
    assert "COUNT(DISTINCT dl.dealer_id)" in SYSTEM_PROMPT


def test_count_of_models_in_city_goes_to_sql_not_units_template():
    count_sql = (
        "SELECT COUNT(DISTINCT m.model) AS models FROM workspace.platform.gold_fact_sales f "
        "JOIN workspace.platform.gold_dim_model m ON f.model_key = m.model_key "
        "JOIN workspace.platform.gold_dim_date d ON f.date_key = d.date_key "
        "JOIN workspace.platform.gold_dim_dealer dl ON f.dealer_key = dl.dealer_key "
        "JOIN workspace.platform.gold_dim_location l ON dl.location_key = l.location_key "
        "WHERE d.year = 2023 AND l.city = 'Montreal'"
    )
    t, run = tools(count_sql)
    result = t["kpi"]("How many different models were sold in Montreal in 2023?")
    assert result["sql"] == count_sql
    assert run.statements == [count_sql]
    assert "SUM(f.units_sold)" not in run.statements[0]


def test_list_of_models_goes_to_sql():
    t, run = tools(VALID_SQL)
    t["kpi"]("Which models were sold in Montreal in 2023?")
    assert run.statements == [VALID_SQL]


def test_french_list_of_models_goes_to_sql():
    t, run = tools(VALID_SQL)
    t["kpi"]("Quels modèles ont été vendus à Montréal en 2023 ?")
    assert run.statements == [VALID_SQL]


def test_entity_intent_does_not_catch_plain_kpi_questions():
    from modules.agents.adapters import entity_intent

    assert entity_intent("Quel était le total des ventes en 2022 ?") is False
    assert entity_intent("How many units were sold in Montreal in 2023?") is False
    assert entity_intent("Which models were sold in 2023?") is True


WINDOW_SQL = (
    "SELECT lag(SUM(f.units_sold)) OVER (ORDER BY d.year) AS prev FROM workspace.platform.gold_fact_sales f "
    "JOIN workspace.platform.gold_dim_date d ON f.date_key = d.date_key"
)
NESTED_SQL = "SELECT SUM(COUNT(f.units_sold)) FROM workspace.platform.gold_fact_sales f"


def test_window_function_is_rejected_then_retried_with_reason():
    llm = SeqLLM([WINDOW_SQL, VALID_SQL])
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=llm)
    result = t["sql"]("How many cars did we sell in 2023?")
    assert result == {"rows": [{"value": 42}], "sql": VALID_SQL}
    assert "window functions" in llm.prompts[1]
    assert run.statements == [VALID_SQL]


def test_nested_aggregate_twice_returns_guard_error_without_run():
    llm = SeqLLM([NESTED_SQL, NESTED_SQL])
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=llm)
    result = t["sql"]("How many cars did we sell in 2023?")
    assert result["error"] == "guard"
    assert "nested" in result["message"]
    assert run.statements == []


def test_ratio_with_plain_sums_passes_shape_check():
    from modules.agents.sql_gen import check_generated

    ratio = "SELECT SUM(f.revenue) / NULLIF(SUM(f.units_sold), 0) AS v FROM workspace.platform.gold_fact_sales f"
    assert check_generated(ratio) == ratio


def test_model_and_month_filter_with_city_goes_to_sql_not_template():
    t, run = tools(VALID_SQL)
    t["kpi"]("How many S-Class are sold in May 2023 in Montreal?")
    assert run.statements == [VALID_SQL]


def test_month_filter_without_city_goes_to_sql():
    t, run = tools(VALID_SQL)
    t["kpi"]("How many units were sold in May 2023?")
    assert run.statements == [VALID_SQL]


def test_model_filter_goes_to_sql():
    t, run = tools(VALID_SQL)
    t["kpi"]("What was the revenue of Model 3 in 2023?")
    assert run.statements == [VALID_SQL]


def test_city_without_filter_still_uses_template():
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=ExplodingLLM())
    t["kpi"]("How many units were sold in Montreal in 2023?")
    assert "l.city = 'Montreal'" in run.statements[0]

def test_forecast_with_model_goes_to_sql():
    t, run = tools(VALID_SQL)
    t["forecast"]("How many S-Class are predicted for the second week in February 2026?")
    assert run.statements == [VALID_SQL]


def test_forecast_without_filter_keeps_company_totals():
    run = FakeRun()
    t = make_tools(run, retriever=None, llm=ExplodingLLM())
    t["forecast"]("What is the forecast for the next weeks?")
    assert "gold_forecast_weekly" in run.statements[0]
    assert "GROUP BY week_start" in run.statements[0]


def test_prompt_has_forecast_table_and_week_rule():
    from modules.agents.sql_gen import SYSTEM_PROMPT

    assert "gold_forecast_weekly AS fc" in SYSTEM_PROMPT
    assert "fc.model_key = m.model_key" in SYSTEM_PROMPT
    assert "'2026-02-09'" in SYSTEM_PROMPT