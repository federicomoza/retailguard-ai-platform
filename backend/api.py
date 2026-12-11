"""
RetailGuard AI — Production FastAPI Service
-------------------------------------------
Exposes Medallion ETL execution, executive KPIs, explainable real-time
fraud scoring, RFM churn insights, and the SQL-grounded BI Copilot.
"""

from __future__ import annotations

from contextlib import closing
import hmac
import json
import os
from pathlib import Path
import sqlite3
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

from ai_engine.copilot import RetailGuardCopilot
from ai_engine.fraud_scorer import ExplainableFraudScorer
from data_pipeline.medallion import run_pipeline

API_KEY = os.getenv("RETAILGUARD_API_KEY", "dev-retailguard-key")
DB_PATH = Path(os.getenv("RETAILGUARD_DB_PATH", "data_store/retailguard.db"))

app = FastAPI(
    title="RetailGuard AI Platform API",
    description="Enterprise E-Commerce & Fintech Intelligence: Medallion ETL, Explainable Fraud Scoring, RFM Churn & BI Copilot.",
    version="1.0.0",
)

scorer = ExplainableFraudScorer()
copilot = RetailGuardCopilot(DB_PATH)


def ensure_bootstrapped() -> None:
    if not DB_PATH.exists():
        run_pipeline(db_path=DB_PATH)


def verify_api_key(x_api_key: str = Header(default="")) -> None:
    if not hmac.compare_digest(x_api_key, API_KEY):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )


class FraudScoreRequest(BaseModel):
    tx_id: str = Field(default="LIVE-TX-001")
    amount_cop: float = Field(..., gt=0, examples=[8900000.0])
    category: str = Field(default="Electronics")
    home_city: str = Field(default="Bogota")
    tx_city: str = Field(default="Cali")
    channel: str = Field(default="E-Commerce")
    is_new_device: bool = Field(default=True)
    velocity_1h: int = Field(default=5, ge=1)
    hour_utc: int = Field(default=3, ge=0, le=23)


class CopilotRequest(BaseModel):
    question: str = Field(..., min_length=3, examples=["What is the fraud exposure and GMV?"])


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "retailguard-ai-platform", "db_ready": DB_PATH.exists()}


@app.post("/pipeline/run", dependencies=[Depends(verify_api_key)])
def trigger_pipeline() -> dict[str, Any]:
    return run_pipeline(db_path=DB_PATH)


@app.get("/kpis/executive", dependencies=[Depends(verify_api_key)])
def executive_kpis() -> dict[str, Any]:
    ensure_bootstrapped()
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS valid_transactions,
                ROUND(SUM(amount_cop), 2) AS gmv_cop,
                ROUND(SUM(gross_margin_cop), 2) AS gross_margin_cop,
                SUM(CASE WHEN decision = 'BLOCK' THEN 1 ELSE 0 END) AS blocked_count,
                ROUND(SUM(CASE WHEN decision = 'BLOCK' THEN amount_cop ELSE 0 END), 2) AS fraud_prevented_cop
            FROM fact_transactions
            """
        ).fetchone()
        by_city = conn.execute(
            """
            SELECT tx_city, COUNT(*) AS tx_count, ROUND(SUM(amount_cop), 2) AS gmv_cop
            FROM fact_transactions
            GROUP BY tx_city
            ORDER BY gmv_cop DESC
            """
        ).fetchall()
    return {**dict(row), "by_city": [dict(c) for c in by_city]}


@app.get("/fraud/alerts", dependencies=[Depends(verify_api_key)])
def list_fraud_alerts(limit: int = 25) -> list[dict[str, Any]]:
    ensure_bootstrapped()
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM gold_fraud_alerts ORDER BY risk_score DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item["factors"] = json.loads(item.pop("factors_json"))
        out.append(item)
    return out


@app.post("/fraud/score", dependencies=[Depends(verify_api_key)])
def score_transaction(payload: FraudScoreRequest) -> dict[str, Any]:
    return scorer.score_transaction(payload.model_dump()).to_dict()


@app.get("/customers/churn", dependencies=[Depends(verify_api_key)])
def list_customer_churn() -> list[dict[str, Any]]:
    ensure_bootstrapped()
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM gold_customer_rfm ORDER BY churn_probability DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/copilot/ask", dependencies=[Depends(verify_api_key)])
def ask_copilot(payload: CopilotRequest) -> dict[str, Any]:
    ensure_bootstrapped()
    return copilot.ask(payload.question)
