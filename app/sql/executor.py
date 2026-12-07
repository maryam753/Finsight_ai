import sys
import time
import threading
import duckdb

sys.path.insert(0, ".")
from app.data.database import DB_PATH
from app.sql.validator import validate_sql

TIMEOUT_SECONDS = 5


def run_safe_query(sql):
    # Layer 1: the guard (raises UnsafeSQLError if the SQL is not safe)
    safe_sql = validate_sql(sql)

    # Layer 2: read-only database connection
    con = duckdb.connect(DB_PATH, read_only=True)
    try:
        con.execute("SET enable_external_access=false")  # no file access
        con.execute("SET lock_configuration=true")       # settings can't be changed back

        # Layer 3: time limit. If the query is too slow, stop it.
        timer = threading.Timer(TIMEOUT_SECONDS, con.interrupt)
        timer.start()
        start = time.time()
        try:
            cursor = con.execute(safe_sql)
            columns = [d[0] for d in cursor.description]
            rows = cursor.fetchall()
        finally:
            timer.cancel()

        return {
            "sql": safe_sql,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "elapsed_ms": round((time.time() - start) * 1000, 1),
        }
    finally:
        con.close()