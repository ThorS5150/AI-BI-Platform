"""Run city test questions through the SQL route and compare with the hand-checked values.

Uses the SQL fallback directly (tools["sql"]), not the router, so the catalog path in
adapters.kpi() does not matter. The agent itself stays unchanged.

Needs .env (Databricks and LLM settings). Run from the repository root:

    python scripts/eval_city.py                                   # unit test set
    python scripts/eval_city.py data/eval/city_ratio_testset.csv  # ratio test set

Expected value: column expected_value, or expected_units_sold for the unit test set.
Rows without an expected value are reported as no_expected and not counted as a match.
Writes data/eval/city_results.csv (or city_ratio_results.csv for another test set).
"""
import csv
import sys
from numbers import Number
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from api.databricks_runner import databricks_runner  # noqa: E402
from modules.agents.adapters import make_tools  # noqa: E402
from modules.llm.factory import get_llm  # noqa: E402

DEFAULT_TESTSET = ROOT / "data/eval/city_testset.csv"
TOLERANCE = 1e-4  # relative to max(1, expected): exact for units, 4 decimals for ratios


def first_number(rows):
    """First numeric value of the first row, e.g. the aggregated units."""
    if not rows:
        return None
    row = rows[0]
    if isinstance(row.get("value"), Number):
        return row["value"]
    numeric = [v for k, v in row.items() if isinstance(v, Number) and "year" not in k.lower()]
    return numeric[-1] if numeric else None


def expected_of(case):
    raw = case.get("expected_value") or case.get("expected_units_sold") or ""
    return float(raw) if raw.strip() else None


def is_match(got, expected):
    return abs(float(got) - expected) <= TOLERANCE * max(1.0, abs(expected))


def main():
    testset = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TESTSET
    if not testset.is_absolute():
        testset = ROOT / testset
    results = testset.with_name(testset.stem.replace("testset", "results") + ".csv")

    with testset.open(encoding="utf-8") as f:
        cases = list(csv.DictReader(f))

    tools = make_tools(databricks_runner(), retriever=None, llm=get_llm())
    out = []
    for case in cases:
        expected = expected_of(case) # takes the expacted value from the csv testset
        result = tools["sql"](case["question"]) # result from the llm created sql statement
        if "error" in result:
            got, status = "", f"error:{result['error']}"
            sql = result.get("sql", "")
        else:
            got = first_number(result["rows"])
            sql = result["sql"]
            if got is None:
                status = "no_number"
            elif expected is None:
                status = "no_expected"
            elif is_match(got, expected):
                status = "match"
            else:
                status = "mismatch"
        expected_text = "" if expected is None else expected
        print(f"{case['id']} {case['city']}: expected {expected_text}, got {got} -> {status}")
        out.append({
            "id": case["id"],
            "city": case["city"],
            "expected": expected_text,
            "got": got,
            "status": status,
            "sql": " ".join(sql.split()),
        })

    with results.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        writer.writeheader()
        writer.writerows(out)
    print(f"Saved {results}")


if __name__ == "__main__":
    main()