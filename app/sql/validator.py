import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ALLOWED_TABLES = {"annual_financial_metrics"}
MAX_ROWS = 100


class UnsafeSQLError(Exception):
    pass
IDENTITY_COLUMNS = ["ticker", "fiscal_year"]


def _is_simple_row_query(tree):
    """One table, no join, no aggregate, no grouping, no subquery: extra columns change nothing."""
    if tree.args.get("joins") or tree.args.get("group") or tree.args.get("distinct"):
        return False
    if tree.find(exp.CTE) or tree.find(exp.Subquery) or tree.find(exp.Window) or tree.find(exp.AggFunc):
        return False
    if any(isinstance(e, exp.Star) for e in tree.expressions):
        return False
    return len(list(tree.find_all(exp.Table))) == 1


def add_identity_columns(tree):
    """Make a simple query also return ticker and fiscal_year, so every number can be matched to its year."""
    if not _is_simple_row_query(tree):
        return tree
    selected = {e.alias_or_name.lower() for e in tree.expressions}
    for column in IDENTITY_COLUMNS:
        if column not in selected:
            tree = tree.select(column)
    return tree

def validate_sql(sql):
    """Return a safe version of the SQL, or raise UnsafeSQLError."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except ParseError as e:
        raise UnsafeSQLError(f"Could not parse SQL: {e}")

    # Rule 1: exactly one statement
    if len(statements) != 1:
        raise UnsafeSQLError("Exactly one SQL statement is allowed")
    tree = statements[0]

    # Rule 2: must be a SELECT
    if not isinstance(tree, exp.Select):
        raise UnsafeSQLError("Only SELECT statements are allowed")

    # Rule 4: no unknown functions (this blocks read_csv, read_text, etc.)
    for node in tree.walk():
        if isinstance(node, (exp.Anonymous, exp.ReadCSV)):
            raise UnsafeSQLError("Unknown or file-reading functions are not allowed")

    # Rule 3: only allowed tables
    cte_names = {cte.alias for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise UnsafeSQLError("Table functions are not allowed")
        if table.db or table.catalog:
            raise UnsafeSQLError("Schema-qualified tables are not allowed")
        if table.name not in ALLOWED_TABLES and table.name not in cte_names:
            raise UnsafeSQLError(f"Table not allowed: {table.name}")
     # Rule 4b: simple queries also return ticker and fiscal_year
    tree = add_identity_columns(tree)

    # Rule 5: always limit the number of rows; a larger or non-numeric LIMIT is replaced by the cap
    limit = tree.args.get("limit")
    if limit is None:
        tree = tree.limit(MAX_ROWS)
    else:
        count = limit.expression
        if count is None or not count.is_int or int(count.name) > MAX_ROWS:
            tree = tree.limit(MAX_ROWS)

    return tree.sql(dialect="duckdb")