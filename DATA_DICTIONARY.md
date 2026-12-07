# Data Dictionary

Database file: data/finsight.duckdb. Vector index: data/chroma (collection "filing_chunks").

## companies
One row per company.
| Column | Type | Meaning |
|---|---|---|
| cik | INTEGER (PK) | SEC company number, the stable identity |
| ticker | VARCHAR | Stock symbol (GOOGL, AMZN, JNJ, KO, TSLA) |
| name | VARCHAR | Company name |

## filings
One row per 10-K report (fiscal years 2023-2025).
| Column | Type | Meaning |
|---|---|---|
| accession_no | VARCHAR (PK) | SEC filing ID, shared by facts and chunks |
| cik | INTEGER | Company |
| form | VARCHAR | Always 10-K |
| fiscal_year | INTEGER | Year of the period end (see rule below) |
| report_date | DATE | Period end date |
| filed_at | DATE | Date the filing was submitted |
| source_url | VARCHAR | Link to the filing on SEC.gov |

## financial_facts
One row per company, metric and fiscal year, cleaned from SEC Company Facts.
| Column | Type | Meaning |
|---|---|---|
| cik | INTEGER | Company |
| metric_code | VARCHAR | revenue, cost_of_revenue, gross_profit, operating_income, net_income, total_assets, total_liabilities, operating_cash_flow |
| value | DOUBLE | Value in full US dollars |
| unit | VARCHAR | USD |
| period_start | DATE | Start of the period (empty for balance sheet items) |
| period_end | DATE | End of the period |
| fiscal_year | INTEGER | See rule below |
| source_tag | VARCHAR | The SEC tag the value came from |
| accession_no | VARCHAR | The filing it came from |
| filed_at | DATE | Filing date |
Primary key: (cik, metric_code, period_end).

## annual_financial_metrics (view)
The only table the SQL assistant may query. One row per ticker and fiscal year, with columns
ticker, fiscal_year, revenue_usd, cost_of_revenue_usd, gross_profit_usd, operating_income_usd,
net_income_usd, total_assets_usd, total_liabilities_usd, operating_cash_flow_usd.
A missing value is NULL, never estimated.

## chunks
Text pieces of Items 1, 1A, 7 and 7A, about 1,000 characters each, with about 200 characters of overlap.
| Column | Type | Meaning |
|---|---|---|
| chunk_id | VARCHAR (PK) | For example TSLA_2024_7_035 (ticker, year, item, index) |
| accession_no | VARCHAR | The filing it came from |
| cik, fiscal_year | | Company and year |
| section_code | VARCHAR | 1, 1A, 7 or 7A |
| section_name | VARCHAR | Section title |
| chunk_index | INTEGER | Position within the section |
| text | VARCHAR | The chunk text |
| source_url | VARCHAR | Link to the filing |

## Vector index (Chroma, collection filing_chunks)
- id = chunk_id; document = chunk text; embedding = BAAI/bge-small-en-v1.5 (384 numbers, cosine distance).
- Metadata: ticker, cik, fiscal_year, section_code, accession_no, source_url.

## Cleaning rules
- Only values from 10-K filings. Income statement and cash flow items must cover 350-380 days.
- If the same period appears in several filings, the most recent filing wins; ties go to the earlier tag in
  metrics.py.
- fiscal_year = year of (period_end minus 20 days), so a year ending on 1 Jan 2023 counts as 2022.
- Known gaps (kept NULL): see DECISIONS.md.