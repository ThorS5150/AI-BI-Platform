"""Adapters: turn a question into tool arguments, and wire the tools for the graph.

v1 limits:
- The KPI name comes from keywords; the year from the question, or DEFAULT_YEAR.
- forecast_tool returns company-wide weekly totals. Series-level keys are not parsed yet.
- Every keyword the router sends to kpi must have a KPI pattern here. If no pattern
  matches, the question goes to the guarded SQL tool instead of failing.
- The SQL tool never raises on bad SQL. It returns an error dict (no_sql, guard, spark).
"""
import re
import unicodedata

from .guard import UnsafeSQL, check_read_only
from .sql_gen import generate_checked_sql, kpi_part
from .tools import forecast_tool, kpi_tool, rag_tool, sql_tool

DEFAULT_YEAR = 2025

YEAR_RE = re.compile(r"\b(20[2][0-5])\b")

# The 17 cities of gold_dim_location (docs/05). The KPI catalog has no city filter yet.
CITIES = (
    "Saint-Jérôme", "Saguenay", "Laval", "Granby", "Blainville", "Sherbrooke", "Quebec City",
    "Lévis", "Gatineau", "Mirabel", "Montreal", "Repentigny", "Longueuil", "Trois-Rivières",
    "Drummondville", "Terrebonne", "Saint-Jean-sur-Richelieu",
)


def _plain(text: str) -> str:
    """Lower case, without accents, so 'Lévis' matches 'levis'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def city_in_question(question: str) -> str | None:
    """Return the city name if the question mentions one of the 17 cities, otherwise None."""
    plain = _plain(question)
    return next((city for city in CITIES if _plain(city) in plain), None)

# Most specific patterns first. The first match wins.
KPI_PATTERNS = [
    (re.compile(r"growth|year[- ]over[- ]year|yoy", re.IGNORECASE), "revenue_growth_yoy"),
    (re.compile(r"prior year|previous year", re.IGNORECASE), "revenue_prior_year"),
    (re.compile(r"average revenue|revenue per (unit|car)|per car|average price", re.IGNORECASE),
     "avg_revenue_per_unit"),
    (re.compile(r"average discount|discount per unit", re.IGNORECASE), "avg_discount_per_unit"),
    (re.compile(r"test.?drive|lead", re.IGNORECASE), "lead_to_test_drive_rate"),
    (re.compile(r"inventory|stock", re.IGNORECASE), "days_of_inventory"),
    (re.compile(r"zero.?sales|no sales", re.IGNORECASE), "zero_sales_share"),
    (re.compile(r"\bunits?\b|sold|\bsell\w*|vendu\w*", re.IGNORECASE), "units_sold"),
    (re.compile(r"revenue|sales|turnover|chiffre|ventes?", re.IGNORECASE), "revenue"),
]


def kpi_from_question(question: str) -> tuple[str, int]:
    """Return (KPI name, year) for a question. Raises ValueError if no KPI matches."""
    name = next((kpi for pattern, kpi in KPI_PATTERNS if pattern.search(question)), None)
    if name is None:
        raise ValueError("No KPI found in question.")
    match = YEAR_RE.search(question)
    year = int(match.group(1)) if match else DEFAULT_YEAR
    return name, year


def make_tools(run, retriever, llm) -> dict:
    """Tools for the graph. Each takes the question and returns its result."""

    def sql(question: str):
        """Generated SQL, checked by the guard before it runs. Returns rows or an error dict."""
        statement, rejection = generate_checked_sql(
            kpi_part(question), llm, check_read_only, UnsafeSQL
        )
        if not statement:
            return {"error": "no_sql", "message": "No statement generated (or the model refused)."}
        if rejection:
            return {"error": "guard", "message": rejection, "sql": statement}
        try:
            rows = sql_tool(statement, run)
        except UnsafeSQL as error:
            return {"error": "guard", "message": str(error), "sql": statement}
        except Exception as error:
            return {"error": "spark", "message": str(error)[:300], "sql": statement}
        return {"rows": rows, "sql": statement}

    def kpi(question: str):
        if city_in_question(question):
            # The catalog KPIs ignore the city, so the answer would be the company total.
            return sql(question)
        try:
            name, year = kpi_from_question(question)
        except ValueError:
            return sql(question)
        try:
            return kpi_tool(name, year, run)
        except UnsafeSQL as error:
            return {"error": "guard", "message": str(error)}
        except Exception as error:
            return {"error": "spark", "message": str(error)[:300]}

    def forecast(question: str):
        return forecast_tool(run)

    def rag(question: str):
        return rag_tool(question, retriever, llm)

    return {"kpi": kpi, "forecast": forecast, "rag": rag, "sql": sql}