"""
AWS Lambda SQS Consumer for Real-Time Fraud Scoring
---------------------------------------------------
Processes SQS transaction event batches using ExplainableFraudScorer,
enforces idempotency, emits CloudWatch JSON logs, and returns partial
batch failure identifiers (`batchItemFailures`).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

from ai_engine.fraud_scorer import ExplainableFraudScorer

scorer = ExplainableFraudScorer()


def _log(level: str, event: str, **fields: Any) -> None:
    print(
        json.dumps(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "level": level,
                "event": event,
                **fields,
            }
        )
    )


def lambda_handler(
    event: dict[str, Any],
    context: Any = None,
    processed_tx_ids: set[str] | None = None,
) -> dict[str, Any]:
    seen = processed_tx_ids if processed_tx_ids is not None else set()
    failures: list[dict[str, str]] = []
    assessments: list[dict[str, Any]] = []

    for record in event.get("Records", []):
        msg_id = str(record.get("messageId", "unknown"))
        try:
            payload = json.loads(record.get("body", "{}"))
            tx_id = str(payload.get("tx_id") or "").strip()
            amount = float(payload["amount_cop"])
            if not tx_id or amount <= 0:
                raise ValueError("tx_id and positive amount_cop are required.")

            if tx_id in seen:
                _log("INFO", "duplicate_tx_skipped", message_id=msg_id, tx_id=tx_id)
                continue

            result = scorer.score_transaction(payload).to_dict()
            seen.add(tx_id)
            assessments.append(result)
            _log(
                "WARN" if result["decision"] == "BLOCK" else "INFO",
                "tx_scored",
                message_id=msg_id,
                tx_id=tx_id,
                risk_score=result["risk_score"],
                decision=result["decision"],
            )
        except Exception as exc:
            _log("ERROR", "tx_processing_failed", message_id=msg_id, error=str(exc))
            failures.append({"itemIdentifier": msg_id})

    return {
        "batchItemFailures": failures,
        "scoredCount": len(assessments),
        "assessments": assessments,
    }
