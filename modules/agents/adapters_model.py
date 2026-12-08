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

from .guard import UnsafeSQL
from .sql_gen import check_generated, generate_checked_sql, kpi_part
from .tools import forecast_tool, kpi_tool, rag_tool, sql_tool

DEFAULT_YEAR = 2025

YEAR_RE = re.compile(r"\b(20[2][0-5])\b")

# The 17 cities of gold_dim_location (docs/05). The KPI catalog has no city filter yet.
CITIES = (
    "Saint-Jérôme", "Saguenay", "Laval", "Granby", "Blainville", "Sherbrooke", "Quebec City",
    "Lévis", "Gatineau", "Mirabel", "Montreal", "Repentigny", "Longueuil", "Trois-Rivières",
    "Drummondville", "Terrebonne", "Saint-Jean-sur-Richelieu",
)

MODELS = ( 
        "1 Series","3 Series","5 Series","7 Series","718 Boxster","718 Cayman","Carrera","A-Class","A3","A4","A5","A6","A7","A8", 
        "C-Class", "CLA", "CLS","CR-V","Civic","F-150","Golf","ID.3","ID.4", "Jetta", "Macan", "Model X","Model Y", "Panamera", 
        "RAV4", "S-Class", "Taycan", "Tiguan",
)


def _plain(text: str) -> str:
    """Lower case, without accents, so 'Lévis' matches 'levis'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def city_in_question(question: str) -> str | None:
    """Return the city name if the question mentions one of the 17 cities, otherwise None."""
    plain = _plain(question)
    return next((city for city in CITIES if _plain(city) in plain), None)

def model_in_question(question: str) -> str | None:
    """Return the model name if the question mentions one of the models, otherwise None."""
    plain = _plain(question)
    return next((model for model in MODELS if _plain(model) in plain), None)

# Questions that ask for a list or a count of models, brands or dealers. They go to the SQL route
# before any KPI pattern or city template, so "sold" in such a question does not pick units_sold.
ENTITY_INTENT = re.compile(
    r"\bwhich\b|\blist\b|\bdifferent\b|\bdistinct\b|\bmodels?\b|\bbrands?\b|\bdealers?\b"
    r"|\bquels\b|\bquelles\b|\bmod[eè]les?\b|\bmarques?\b|\bconcessionnaires?\b",
    re.IGNORECASE,
)


def entity_intent(question: str) -> bool:
    """True if the question asks for a list or a count of models, brands or dealers."""
    return bool(ENTITY_INTENT.search(question))


# Fixed SQL for city questions. The model never writes these: the city comes from CITIES,
# the year from the question, and the KPI expression is fixed here.
CITY_KPI_SQL = {
    "units_sold": "SUM(f.units_sold)",
    "revenue": "SUM(f.revenue)",
    "avg_revenue_per_unit": "SUM(f.revenue) / NULLIF(SUM(f.units_sold), 0)",
    "avg_discount_per_unit": "SUM(f.discount * f.units_sold) / NULLIF(SUM(f.units_sold), 0)",
    "lead_to_test_drive_rate": "SUM(f.test_drives_booked) / NULLIF(SUM(f.online_leads), 0)",
}

MODEL_KPI_SQL = {
    "units_sold": "SUM(f.units_sold)",
    "revenue": "SUM(f.revenue)",
    "avg_revenue_per_unit": "SUM(f.revenue) / NULLIF(SUM(f.units_sold), 0)",
    "avg_discount_per_unit": "SUM(f.discount * f.units_sold) / NULLIF(SUM(f.units_sold), 0)",
    "lead_to_test_drive_rate": "SUM(f.test_drives_booked) / NULLIF(SUM(f.online_leads), 0)",
}

def city_statement(kpi: str, city: str, year: int) -> str:
    """Build the SQL for a city KPI from the fixed template. The city must be in CITIES."""
    if city not in CITIES:
        raise ValueError(f"Unknown city: {city!r}")
    return (
        f"SELECT {CITY_KPI_SQL[kpi]} AS value "
        "FROM workspace.platform.gold_fact_sales f "
        "JOIN workspace.platform.gold_dim_date d ON f.date_key = d.date_key "
        "JOIN workspace.platform.gold_dim_dealer dl ON f.dealer_key = dl.dealer_key "
        "JOIN workspace.platform.gold_dim_location l ON dl.location_key = l.location_key "
        f"WHERE d.year = {int(year)} AND l.city = '{city}'"
    )

def model_statement(kpi: str, city: str, model: str, year: int) -> str:
    """Build the SQL for a model KPI from the fixed template. The model must be in MODELS."""
    if model not in MODELS:
        raise ValueError(f"Unknown model: {model!r}")
    return (
        f"SELECT {MODEL_KPI_SQL[kpi]} AS value "
        "FROM workspace.platform.gold_fact_sales f "
        "JOIN workspace.platform.gold_dim_date d ON f.date_key = d.date_key "
        "JOIN workspace.platform.gold_dim_dealer dl ON f.dealer_key = dl.dealer_key "
        "JOIN workspace.platform.gold_dim_location l ON dl.location_key = l.location_key "
        "JOIN workspace.platform.gold_dim_model m on f.model_key = m.model_key"
        f"WHERE d.year = {int(year)} AND l.city = '{city} AND m.model = '{model}"
    )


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
    (re.compile(r"\bunits?\b|sold|\bsell\w*|vendu\w*|ventes?", re.IGNORECASE), "units_sold"),
    (re.compile(r"revenue|sales|turnover|chiffre", re.IGNORECASE), "revenue"),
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
            kpi_part(question), llm, check_generated, UnsafeSQL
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

    def city_kpi(question: str, city: str):
        """City questions: fixed SQL for the known KPIs, the LLM route for the rest."""
        try:
            name, year = kpi_from_question(question)
        except ValueError:
            return sql(question)
        if name not in CITY_KPI_SQL:
            return sql(question)
        statement = city_statement(name, city, year)
        try:
            rows = sql_tool(statement, run)
        except UnsafeSQL as error:
            return {"error": "guard", "message": str(error), "sql": statement}
        except Exception as error:
            return {"error": "spark", "message": str(error)[:300], "sql": statement}
        return {"rows": rows, "sql": statement}
# selber
    def model_kpi(question: str, city: str, model: str):
        """Model questions: fixed SQL for the known KPIs, the LLM route for the rest."""
        try:
            name, year = kpi_from_question(question)
        except ValueError:
            return sql(question)
        if name not in MODEL_KPI_SQL:
            return sql(question)
        statement = model_statement(name, city, model, year)
        try:
            rows = sql_tool(statement, run)
        except UnsafeSQL as error:
            return {"error": "guard", "message": str(error), "sql": statement}
        except Exception as error:
            return {"error": "spark", "message": str(error)[:300], "sql": statement}
        return {"rows": rows, "sql": statement}
# ende selber

    def kpi(question: str):
        if entity_intent(question):
            # Lists and counts of models, brands or dealers are not KPIs: the SQL route answers them.
            return sql(question)
        city = city_in_question(question)
        if city:
            # The catalog KPIs ignore the city, so the answer would be the company total.
            return city_kpi(question, city)
        model = model_in_question(question)
        if model:
            # The catalog KPIs ignore the model, so the answer would be the company total.
            return model_kpi(question, city, model)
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