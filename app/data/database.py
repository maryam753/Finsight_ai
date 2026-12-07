import duckdb

DB_PATH = "data/finsight.duckdb"

COMPANIES = [
    (1652044, "GOOGL", "Alphabet Inc."),
    (1018724, "AMZN", "Amazon.com, Inc."),
    (200406, "JNJ", "Johnson & Johnson"),
    (21344, "KO", "Coca-Cola Co"),
    (1318605, "TSLA", "Tesla, Inc."),
]

def get_connection():
    return duckdb.connect(DB_PATH)

def create_tables(con):
    con.execute("""
        CREATE TABLE IF NOT EXISTS companies (
            cik INTEGER PRIMARY KEY,
            ticker VARCHAR,
            name VARCHAR
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS financial_facts (
            cik INTEGER,
            metric_code VARCHAR,
            value DOUBLE,
            unit VARCHAR,
            period_start DATE,
            period_end DATE,
            fiscal_year INTEGER,
            source_tag VARCHAR,
            accession_no VARCHAR,
            filed_at DATE,
            PRIMARY KEY (cik, metric_code, period_end)
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS filings (
            accession_no VARCHAR PRIMARY KEY,
            cik INTEGER,
            form VARCHAR,
            fiscal_year INTEGER,
            report_date DATE,
            filed_at DATE,
            source_url VARCHAR
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id VARCHAR PRIMARY KEY,
            accession_no VARCHAR,
            cik INTEGER,
            fiscal_year INTEGER,
            section_code VARCHAR,
            section_name VARCHAR,
            chunk_index INTEGER,
            text VARCHAR,
            source_url VARCHAR
        )
    """)

def load_companies(con):
    for cik, ticker, name in COMPANIES:
        con.execute(
            "INSERT OR REPLACE INTO companies VALUES (?, ?, ?)",
            [cik, ticker, name],
        )

if __name__ == "__main__":
    con = get_connection()
    create_tables(con)
    load_companies(con)
    print(con.execute("SELECT * FROM companies").fetchall())
    con.close()