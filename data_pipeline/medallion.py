"""
Medallion Architecture Orchestrator (Bronze -> Silver -> Gold Star Schema)
--------------------------------------------------------------------------
Executes the full RetailGuard AI data pipeline into SQLite:
  - Bronze: immutable raw landing (`bronze_raw_transactions`)
  - Quarantine: rejected dirty rows (`dq_quarantine`)
  - Silver: validated, margin-enriched records (`silver_clean_transactions`)
  - Gold Star Schema: `dim_customers`, `dim_products`, `dim_cities`,
    `fact_transactions`, `gold_fraud_alerts`, and `gold_customer_rfm`.
"""

from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from ai_engine.churn_predictor import RFMChurnAnalyzer
from ai_engine.fraud_scorer import ExplainableFraudScorer
from data_pipeline.quality import DataQualityGate
from data_pipeline.seed_transactions import CITIES, generate_dataset

CITY_REGION_MAP = {c["city"]: c["region"] for c in CITIES}


class MedallionOrchestrator:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.dq_gate = DataQualityGate()
        self.fraud_scorer = ExplainableFraudScorer()
        self.rfm_analyzer = RFMChurnAnalyzer()

    def _reset_and_init_schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(
            """
            DROP TABLE IF EXISTS gold_fraud_alerts;
            DROP TABLE IF EXISTS gold_customer_rfm;
            DROP TABLE IF EXISTS fact_transactions;
            DROP TABLE IF EXISTS dim_customers;
            DROP TABLE IF EXISTS dim_products;
            DROP TABLE IF EXISTS dim_cities;
            DROP TABLE IF EXISTS silver_clean_transactions;
            DROP TABLE IF EXISTS dq_quarantine;
            DROP TABLE IF EXISTS bronze_raw_transactions;

            CREATE TABLE bronze_raw_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tx_id TEXT,
                payload_json TEXT NOT NULL,
                ingested_at_utc TEXT NOT NULL
            );

            CREATE TABLE dq_quarantine (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tx_id TEXT NOT NULL,
                rule_failed TEXT NOT NULL,
                reason TEXT NOT NULL,
                raw_json TEXT NOT NULL,
                quarantined_at_utc TEXT NOT NULL
            );

            CREATE TABLE silver_clean_transactions (
                tx_id TEXT PRIMARY KEY,
                tx_timestamp TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                home_city TEXT NOT NULL,
                tx_city TEXT NOT NULL,
                channel TEXT NOT NULL,
                product_sku TEXT NOT NULL,
                category TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                amount_cop REAL NOT NULL,
                cost_cop REAL NOT NULL,
                gross_margin_cop REAL NOT NULL,
                is_new_device INTEGER NOT NULL,
                velocity_1h INTEGER NOT NULL
            );

            CREATE TABLE dim_customers (
                customer_id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                home_city TEXT NOT NULL
            );

            CREATE TABLE dim_products (
                product_sku TEXT PRIMARY KEY,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL
            );

            CREATE TABLE dim_cities (
                city_name TEXT PRIMARY KEY,
                region TEXT NOT NULL
            );

            CREATE TABLE fact_transactions (
                tx_id TEXT PRIMARY KEY,
                tx_timestamp TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                product_sku TEXT NOT NULL,
                tx_city TEXT NOT NULL,
                channel TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                amount_cop REAL NOT NULL,
                cost_cop REAL NOT NULL,
                gross_margin_cop REAL NOT NULL,
                risk_score INTEGER NOT NULL,
                risk_tier TEXT NOT NULL,
                decision TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES dim_customers(customer_id),
                FOREIGN KEY (product_sku) REFERENCES dim_products(product_sku),
                FOREIGN KEY (tx_city) REFERENCES dim_cities(city_name)
            );

            CREATE TABLE gold_fraud_alerts (
                tx_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                tx_city TEXT NOT NULL,
                channel TEXT NOT NULL,
                amount_cop REAL NOT NULL,
                risk_score INTEGER NOT NULL,
                risk_tier TEXT NOT NULL,
                decision TEXT NOT NULL,
                factors_json TEXT NOT NULL
            );

            CREATE TABLE gold_customer_rfm (
                customer_id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                home_city TEXT NOT NULL,
                recency_days INTEGER NOT NULL,
                frequency INTEGER NOT NULL,
                monetary_cop REAL NOT NULL,
                rfm_segment TEXT NOT NULL,
                churn_probability REAL NOT NULL,
                recommended_action TEXT NOT NULL
            );
            """
        )

    def run(self, raw_records: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        records = raw_records if raw_records is not None else generate_dataset()
        now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

        dq_report = self.dq_gate.evaluate(records)

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db_path)) as conn:
            self._reset_and_init_schema(conn)

            # 1. Bronze raw landing
            conn.executemany(
                "INSERT INTO bronze_raw_transactions (tx_id, payload_json, ingested_at_utc) VALUES (?, ?, ?)",
                [(str(r.get("tx_id") or ""), json.dumps(r), now_utc) for r in records],
            )

            # 2. Quarantine rejected rows
            conn.executemany(
                "INSERT INTO dq_quarantine (tx_id, rule_failed, reason, raw_json, quarantined_at_utc) VALUES (?, ?, ?, ?, ?)",
                [
                    (q.tx_id, q.rule_failed, q.reason, json.dumps(q.raw_payload), now_utc)
                    for q in dq_report.quarantined_records
                ],
            )

            # 3. Silver & Gold Star Schema + AI Fraud Scoring
            fraud_alerts_count = 0
            fraud_prevented_cop = 0.0
            total_gmv_cop = 0.0
            total_margin_cop = 0.0
            rfm_input: list[dict[str, Any]] = []

            for clean in dq_report.valid_records:
                conn.execute(
                    """
                    INSERT INTO silver_clean_transactions (
                        tx_id, tx_timestamp, customer_id, home_city, tx_city, channel,
                        product_sku, category, quantity, amount_cop, cost_cop,
                        gross_margin_cop, is_new_device, velocity_1h
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean.tx_id,
                        clean.tx_timestamp,
                        clean.customer_id,
                        clean.home_city,
                        clean.tx_city,
                        clean.channel,
                        clean.product_sku,
                        clean.category,
                        clean.quantity,
                        clean.amount_cop,
                        clean.cost_cop,
                        clean.gross_margin_cop,
                        int(clean.is_new_device),
                        clean.velocity_1h,
                    ),
                )

                conn.execute(
                    "INSERT OR IGNORE INTO dim_customers (customer_id, customer_name, home_city) VALUES (?, ?, ?)",
                    (clean.customer_id, clean.customer_name, clean.home_city),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO dim_products (product_sku, product_name, category) VALUES (?, ?, ?)",
                    (clean.product_sku, clean.product_name, clean.category),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO dim_cities (city_name, region) VALUES (?, ?)",
                    (clean.tx_city, CITY_REGION_MAP.get(clean.tx_city, "Colombia")),
                )

                assessment = self.fraud_scorer.score_transaction(asdict(clean))

                conn.execute(
                    """
                    INSERT INTO fact_transactions (
                        tx_id, tx_timestamp, customer_id, product_sku, tx_city, channel,
                        quantity, amount_cop, cost_cop, gross_margin_cop,
                        risk_score, risk_tier, decision
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean.tx_id,
                        clean.tx_timestamp,
                        clean.customer_id,
                        clean.product_sku,
                        clean.tx_city,
                        clean.channel,
                        clean.quantity,
                        clean.amount_cop,
                        clean.cost_cop,
                        clean.gross_margin_cop,
                        assessment.risk_score,
                        assessment.risk_tier,
                        assessment.decision,
                    ),
                )

                total_gmv_cop += clean.amount_cop
                total_margin_cop += clean.gross_margin_cop
                rfm_input.append(asdict(clean))

                if assessment.decision in ("BLOCK", "REVIEW"):
                    fraud_alerts_count += 1
                    if assessment.decision == "BLOCK":
                        fraud_prevented_cop += clean.amount_cop
                    conn.execute(
                        """
                        INSERT INTO gold_fraud_alerts (
                            tx_id, customer_id, tx_city, channel, amount_cop,
                            risk_score, risk_tier, decision, factors_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            clean.tx_id,
                            clean.customer_id,
                            clean.tx_city,
                            clean.channel,
                            clean.amount_cop,
                            assessment.risk_score,
                            assessment.risk_tier,
                            assessment.decision,
                            json.dumps([asdict(f) for f in assessment.factors]),
                        ),
                    )

            # 4. Gold Customer RFM & Churn table
            rfm_rows = self.rfm_analyzer.analyze(rfm_input)
            conn.executemany(
                """
                INSERT INTO gold_customer_rfm (
                    customer_id, customer_name, home_city, recency_days, frequency,
                    monetary_cop, rfm_segment, churn_probability, recommended_action
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r.customer_id,
                        r.customer_name,
                        r.home_city,
                        r.recency_days,
                        r.frequency,
                        r.monetary_cop,
                        r.rfm_segment,
                        r.churn_probability,
                        r.recommended_action,
                    )
                    for r in rfm_rows
                ],
            )
            conn.commit()

        gross_margin_pct = round(100.0 * total_margin_cop / max(1.0, total_gmv_cop), 2)
        return {
            "status": "SUCCESS",
            "db_path": str(self.db_path),
            "bronze_count": dq_report.total_bronze,
            "silver_count": len(dq_report.valid_records),
            "quarantined_count": len(dq_report.quarantined_records),
            "dq_score_pct": dq_report.dq_health_score_pct,
            "dq_rule_breakdown": dq_report.rule_breakdown,
            "fraud_alerts_count": fraud_alerts_count,
            "fraud_prevented_cop": round(fraud_prevented_cop, 2),
            "gmv_cop": round(total_gmv_cop, 2),
            "gross_margin_pct": gross_margin_pct,
            "rfm_customers_count": len(rfm_rows),
        }


def run_pipeline(records: list[dict[str, Any]] | None = None, db_path: Path | str = "data_store/retailguard.db") -> dict[str, Any]:
    return MedallionOrchestrator(Path(db_path)).run(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RetailGuard AI Medallion ETL Pipeline.")
    parser.add_argument("--db", default="data_store/retailguard.db", help="Path to SQLite Star Schema DB.")
    parser.add_argument("--rows", type=int, default=200, help="Number of valid synthetic transactions to seed.")
    args = parser.parse_args()

    summary = run_pipeline(generate_dataset(seed=42, n_valid=args.rows), Path(args.db))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
