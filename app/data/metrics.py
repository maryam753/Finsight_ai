# "period" = covers a time span (income statement, cash flow)
# "instant" = a single date (balance sheet)

METRICS = {
    "revenue": {
        "type": "period",
        "tags": [
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "SalesRevenueNet",
        ],
    },
    "cost_of_revenue": {
        "type": "period",
        "tags": ["CostOfRevenue", "CostOfGoodsAndServicesSold"],
    },
    "gross_profit": {"type": "period", "tags": ["GrossProfit"]},
    "operating_income": {"type": "period", "tags": ["OperatingIncomeLoss"]},
    "net_income": {"type": "period", "tags": ["NetIncomeLoss"]},
    "total_assets": {"type": "instant", "tags": ["Assets"]},
    "total_liabilities": {"type": "instant", "tags": ["Liabilities"]},
    "operating_cash_flow": {
        "type": "period",
        "tags": ["NetCashProvidedByUsedInOperatingActivities"],
    },
}