# Backend changes (app/api/main.py): targeted, nothing is rewritten

## 1. CORS (needed when the frontend runs on another domain, e.g. Railway)
Add near the top imports:
```python
from fastapi.middleware.cors import CORSMiddleware
```
Add right after `app = FastAPI(title="FinSight AI", version="0.1")`:
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
```

## 2. `/metrics` endpoint (feeds Quick metrics and Trend cards)
Add below `/evaluation/summary`. It only reads the same `annual_financial_metrics` view the SQL assistant is allowed to use.
```python
from app.common.schemas import VALID_TICKERS


@app.get("/metrics")
def metrics(ticker: str):
    t = ticker.upper()
    if t not in VALID_TICKERS:
        raise HTTPException(status_code=422, detail="Unknown ticker. Allowed: " + ", ".join(sorted(VALID_TICKERS)))
    with _lock:
        con = get_connection()
        try:
            cur = con.execute(
                "SELECT fiscal_year, revenue_usd, gross_profit_usd, operating_income_usd, "
                "net_income_usd, operating_cash_flow_usd "
                "FROM annual_financial_metrics WHERE ticker = ? ORDER BY fiscal_year",
                [t],
            )
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        finally:
            con.close()
    return {"ticker": t, "rows": rows}
```
Check: `curl "http://127.0.0.1:8000/metrics?ticker=AMZN"`
