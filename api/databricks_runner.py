"""SQL runner for the local API: runs statements on a Databricks SQL warehouse.

Reads DATABRICKS_HOST, DATABRICKS_HTTP_PATH and DATABRICKS_TOKEN from the environment
(.env, which is git-ignored). Values are never printed or logged. Only the names of
missing variables appear in error messages.
Requires databricks-sql-connector (see requirements.txt).
"""
import os
from databricks import sql

def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")
    return value


def databricks_runner():
    """Return a runner (SQL string -> list of row dicts). Connects per call, which is simple and fine for a demo."""

    host = _required("DATABRICKS_HOST")
    http_path = _required("DATABRICKS_HTTP_PATH")
    token = _required("DATABRICKS_TOKEN")

    def run(statement: str) -> list[dict]:
        with sql.connect(server_hostname=host, http_path=http_path, access_token=token) as conn:
            with conn.cursor() as cursor:
                cursor.execute(statement)
                columns = [column[0] for column in cursor.description]
                return [dict(zip(columns, row)) for row in cursor.fetchall()]

    return run