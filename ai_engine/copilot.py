"""
RetailGuard AI BI Copilot
-------------------------
Answers natural-language ES/EN executive questions grounded directly in
live SQL queries against the Gold Star Schema, with optional LLM synthesis
when LLM_API_KEY is configured.
"""

from __future__ import annotations

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from typing import Any
import urllib.error
import urllib.request


class RetailGuardCopilot:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def _query_metrics(self) -> dict[str, Any]:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            exec_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS tx_count,
                    ROUND(COALESCE(SUM(amount_cop), 0), 2) AS gmv_cop,
                    ROUND(COALESCE(SUM(gross_margin_cop), 0), 2) AS margin_cop,
                    SUM(CASE WHEN decision = 'BLOCK' THEN 1 ELSE 0 END) AS blocked_count,
                    SUM(CASE WHEN decision = 'REVIEW' THEN 1 ELSE 0 END) AS review_count,
                    ROUND(COALESCE(SUM(CASE WHEN decision = 'BLOCK' THEN amount_cop ELSE 0 END), 0), 2) AS fraud_prevented_cop
                FROM fact_transactions
                """
            ).fetchone()

            top_city = conn.execute(
                """
                SELECT tx_city, ROUND(SUM(amount_cop), 2) AS city_gmv
                FROM fact_transactions
                GROUP BY tx_city
                ORDER BY city_gmv DESC
                LIMIT 1
                """
            ).fetchone()

            dq_row = conn.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM bronze_raw_transactions) AS bronze_total,
                    (SELECT COUNT(*) FROM dq_quarantine) AS quarantined_total
                """
            ).fetchone()

            churn_row = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN rfm_segment IN ('At-Risk', 'Hibernating') THEN 1 ELSE 0 END) AS at_risk_count,
                    COUNT(*) AS total_customers
                FROM gold_customer_rfm
                """
            ).fetchone()

        gmv = float(exec_row["gmv_cop"] or 0.0)
        margin = float(exec_row["margin_cop"] or 0.0)
        margin_pct = round(100.0 * margin / max(1.0, gmv), 2)
        bronze = int(dq_row["bronze_total"] or 0)
        quarantined = int(dq_row["quarantined_total"] or 0)
        dq_pct = round(100.0 * (bronze - quarantined) / max(1, bronze), 2)

        return {
            "tx_count": int(exec_row["tx_count"]),
            "gmv_cop": gmv,
            "margin_pct": margin_pct,
            "blocked_count": int(exec_row["blocked_count"] or 0),
            "review_count": int(exec_row["review_count"] or 0),
            "fraud_prevented_cop": float(exec_row["fraud_prevented_cop"] or 0.0),
            "top_city": top_city["tx_city"] if top_city else "Bogota",
            "top_city_gmv": float(top_city["city_gmv"]) if top_city else 0.0,
            "bronze_total": bronze,
            "quarantined_total": quarantined,
            "dq_pct": dq_pct,
            "at_risk_customers": int(churn_row["at_risk_count"] or 0),
            "total_customers": int(churn_row["total_customers"] or 0),
        }

    def ask(self, question: str) -> dict[str, Any]:
        metrics = self._query_metrics()
        q = question.strip().lower()

        llm_reply = self._try_llm(question, metrics)
        if llm_reply:
            return {"question": question, "mode": "llm-grounded", "answer": llm_reply, "metrics": metrics}

        if any(k in q for k in ("fraud", "riesgo", "bloque", "risk", "alert")):
            answer = (
                f"Fraud Shield SQL summary: {metrics['blocked_count']} transactions blocked (CRITICAL) "
                f"and {metrics['review_count']} flagged for REVIEW, preventing "
                f"${metrics['fraud_prevented_cop']:,.0f} COP in potential fraud exposure."
            )
        elif any(k in q for k in ("calidad", "dq", "quarantine", "cuarentena", "quality", "bronze")):
            answer = (
                f"Medallion DQ Gate: {metrics['dq_pct']}% health score across {metrics['bronze_total']} Bronze rows. "
                f"{metrics['quarantined_total']} defective rows were quarantined before Silver/Gold promotion."
            )
        elif any(k in q for k in ("churn", "rfm", "cliente", "customer", "reten")):
            answer = (
                f"Customer RFM Insight: {metrics['at_risk_customers']} of {metrics['total_customers']} customers "
                "are in At-Risk or Hibernating tiers and prioritized for automated retention campaigns."
            )
        elif any(k in q for k in ("ciudad", "city", "region", "bogota", "medellin")):
            answer = (
                f"Regional Leader: {metrics['top_city']} leads with "
                f"${metrics['top_city_gmv']:,.0f} COP out of ${metrics['gmv_cop']:,.0f} COP total GMV."
            )
        elif any(k in q for k in ("power", "bi", "dax", "star")):
            answer = (
                "Power BI Star Schema ready: fact_transactions connects to dim_customers, dim_products, "
                "and dim_cities, backed by YoY %, Rolling 7D Fraud Spike, and ABC Pareto DAX measures."
            )
        elif any(k in q for k in ("aws", "cloud", "terraform", "lambda", "sqs")):
            answer = (
                "AWS Architecture: Terraform provisions VPC, encrypted S3 Medallion Lake, SQS + DLQ, ECR, "
                "and least-privilege IAM, paired with a Python Lambda SQS fraud-scoring consumer."
            )
        else:
            answer = (
                f"Executive Summary ({metrics['tx_count']} valid Gold tx): GMV = ${metrics['gmv_cop']:,.0f} COP "
                f"(Gross Margin {metrics['margin_pct']}%), DQ Health = {metrics['dq_pct']}%, "
                f"Fraud Prevented = ${metrics['fraud_prevented_cop']:,.0f} COP, Top City = {metrics['top_city']}."
            )

        return {"question": question, "mode": "sql-grounded", "answer": answer, "metrics": metrics}

    @staticmethod
    def _try_llm(question: str, metrics: dict[str, Any]) -> str | None:
        api_key = os.getenv("LLM_API_KEY", "").strip()
        if not api_key:
            return None
        endpoint = os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Answer concisely using ONLY these verified SQL metrics."},
                {"role": "user", "content": f"Metrics: {json.dumps(metrics)}\nQuestion: {question}"},
            ],
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
        except (urllib.error.URLError, KeyError, IndexError, ValueError):
            return None
