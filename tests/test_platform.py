"""Unit and integration tests for RetailGuard AI Platform."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from ai_engine.churn_predictor import RFMChurnAnalyzer
from ai_engine.copilot import RetailGuardCopilot
from ai_engine.fraud_scorer import ExplainableFraudScorer
from data_pipeline.medallion import run_pipeline
from data_pipeline.quality import DataQualityGate
from data_pipeline.seed_transactions import generate_dataset
from infra.lambda_ingest import lambda_handler


class TestRetailGuardPlatform(unittest.TestCase):
    def test_seed_dataset_is_deterministic_and_includes_dirty_rows(self) -> None:
        ds1 = generate_dataset(seed=42, n_valid=200)
        ds2 = generate_dataset(seed=42, n_valid=200)
        self.assertEqual(len(ds1), 212)
        self.assertEqual(ds1[0], ds2[0])

    def test_dq_gate_quarantines_all_12_dirty_rows(self) -> None:
        raw = generate_dataset(seed=42, n_valid=200)
        report = DataQualityGate().evaluate(raw)
        self.assertEqual(len(report.valid_records), 200)
        self.assertEqual(len(report.quarantined_records), 12)
        self.assertGreater(report.dq_health_score_pct, 90.0)
        self.assertIn("UNIQUE_TX_ID", report.rule_breakdown)
        self.assertIn("POSITIVE_AMOUNT", report.rule_breakdown)

    def test_fraud_scorer_low_vs_critical_explainability(self) -> None:
        scorer = ExplainableFraudScorer()
        low = scorer.score_transaction(
            {
                "tx_id": "TX-OK",
                "amount_cop": 350000.0,
                "category": "Home Office",
                "home_city": "Bogota",
                "tx_city": "Bogota",
                "channel": "POS Retail",
                "is_new_device": False,
                "velocity_1h": 1,
                "hour_utc": 15,
            }
        )
        self.assertEqual(low.decision, "ALLOW")
        self.assertEqual(low.risk_tier, "LOW")
        self.assertEqual(low.risk_score, 0)

        critical = scorer.score_transaction(
            {
                "tx_id": "TX-BAD",
                "amount_cop": 9500000.0,
                "category": "Electronics",
                "home_city": "Bogota",
                "tx_city": "Cali",
                "channel": "E-Commerce",
                "is_new_device": True,
                "velocity_1h": 6,
                "hour_utc": 2,
            }
        )
        self.assertEqual(critical.decision, "BLOCK")
        self.assertEqual(critical.risk_tier, "CRITICAL")
        self.assertGreaterEqual(critical.risk_score, 75)
        signals = {f.signal for f in critical.factors}
        self.assertIn("HIGH_TICKET_OUTLIER", signals)
        self.assertIn("VELOCITY_BURST", signals)
        self.assertIn("GEO_MISMATCH", signals)

    def test_medallion_pipeline_builds_star_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "rg_test.db"
            summary = run_pipeline(generate_dataset(seed=42, n_valid=200), db_path)

            self.assertEqual(summary["status"], "SUCCESS")
            self.assertEqual(summary["bronze_count"], 212)
            self.assertEqual(summary["silver_count"], 200)
            self.assertEqual(summary["quarantined_count"], 12)
            self.assertGreater(summary["fraud_alerts_count"], 5)
            self.assertGreater(summary["gmv_cop"], 0)

            with closing(sqlite3.connect(db_path)) as conn:
                fact_cnt = conn.execute("SELECT COUNT(*) FROM fact_transactions").fetchone()[0]
                dim_cust = conn.execute("SELECT COUNT(*) FROM dim_customers").fetchone()[0]
                rfm_cnt = conn.execute("SELECT COUNT(*) FROM gold_customer_rfm").fetchone()[0]
                self.assertEqual(fact_cnt, 200)
                self.assertGreaterEqual(dim_cust, 30)
                self.assertEqual(rfm_cnt, dim_cust)

    def test_rfm_churn_segments_and_copilot_sql_grounding(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "rg_copilot.db"
            run_pipeline(generate_dataset(seed=42, n_valid=200), db_path)

            copilot = RetailGuardCopilot(db_path)
            fraud_ans = copilot.ask("What is the fraud exposure?")
            self.assertEqual(fraud_ans["mode"], "sql-grounded")
            self.assertIn("Fraud Shield", fraud_ans["answer"])

            dq_ans = copilot.ask("Tell me about data quality quarantine")
            self.assertIn("12 defective rows", dq_ans["answer"])

    def test_rfm_analyzer_identifies_hibernating_customer(self) -> None:
        analyzer = RFMChurnAnalyzer()
        sample = [
            {
                "tx_id": "T1",
                "tx_timestamp": "2026-12-01T12:00:00+00:00",
                "customer_id": "C-NEW",
                "customer_name": "New",
                "home_city": "Bogota",
                "amount_cop": 500000.0,
            },
            {
                "tx_id": "T2",
                "tx_timestamp": "2026-09-01T12:00:00+00:00",
                "customer_id": "C-OLD",
                "customer_name": "Old",
                "home_city": "Cali",
                "amount_cop": 400000.0,
            },
        ]
        rfm = {r.customer_id: r for r in analyzer.analyze(sample)}
        self.assertEqual(rfm["C-OLD"].rfm_segment, "Hibernating")
        self.assertGreater(rfm["C-OLD"].churn_probability, 0.75)

    def test_aws_lambda_sqs_partial_batch_failure_and_idempotency(self) -> None:
        seen = {"TX-DUP"}
        event = {
            "Records": [
                {
                    "messageId": "m-1",
                    "body": json.dumps(
                        {
                            "tx_id": "TX-LIVE-1",
                            "amount_cop": 9000000.0,
                            "category": "Electronics",
                            "home_city": "Bogota",
                            "tx_city": "Medellin",
                            "channel": "Mobile App",
                            "is_new_device": True,
                            "velocity_1h": 5,
                            "hour_utc": 2,
                        }
                    ),
                },
                {"messageId": "m-2", "body": json.dumps({"tx_id": "TX-BAD", "amount_cop": -10})},
                {"messageId": "m-3", "body": json.dumps({"tx_id": "TX-DUP", "amount_cop": 100000})},
            ]
        }
        res = lambda_handler(event, processed_tx_ids=seen)
        self.assertEqual(res["scoredCount"], 1)
        self.assertEqual(res["batchItemFailures"], [{"itemIdentifier": "m-2"}])
        self.assertEqual(res["assessments"][0]["decision"], "BLOCK")

    def test_copilot_handles_regional_powerbi_and_aws_queries(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "rg_topics.db"
            run_pipeline(generate_dataset(seed=42, n_valid=200), db_path)
            copilot = RetailGuardCopilot(db_path)

            city_ans = copilot.ask("Cual es la ciudad lider?")
            self.assertIn("Regional Leader", city_ans["answer"])

            pbi_ans = copilot.ask("Power BI DAX")
            self.assertIn("fact_transactions", pbi_ans["answer"])

            aws_ans = copilot.ask("AWS Terraform Lambda")
            self.assertIn("Terraform", aws_ans["answer"])

    def test_fraud_scorer_medium_review_tier(self) -> None:
        scorer = ExplainableFraudScorer()
        medium = scorer.score_transaction(
            {
                "tx_id": "TX-MED",
                "amount_cop": 4_500_000.0,
                "category": "Electronics",
                "home_city": "Bogota",
                "tx_city": "Medellin",
                "channel": "E-Commerce",
                "is_new_device": False,
                "velocity_1h": 2,
                "hour_utc": 16,
            }
        )
        self.assertEqual(medium.decision, "REVIEW")
        self.assertEqual(medium.risk_tier, "MEDIUM")
        self.assertGreaterEqual(medium.risk_score, 30)
        self.assertLess(medium.risk_score, 55)

    def test_quality_gate_rejects_non_numeric_and_invalid_domain(self) -> None:
        raw = [
            {
                "tx_id": "TX-BAD-NUM",
                "tx_timestamp": "2026-12-01T10:00:00+00:00",
                "customer_id": "CUST-1",
                "home_city": "Bogota",
                "tx_city": "Bogota",
                "channel": "E-Commerce",
                "product_sku": "SKU-1",
                "category": "Electronics",
                "quantity": "abc",
                "amount_cop": 100000,
                "cost_cop": 50000,
                "currency": "COP",
            }
        ]
        report = DataQualityGate().evaluate(raw)
        self.assertEqual(len(report.valid_records), 0)
        self.assertEqual(report.quarantined_records[0].rule_failed, "NUMERIC_TYPES")


if __name__ == "__main__":
    unittest.main()
