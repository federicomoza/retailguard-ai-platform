"""
Data Quality Gate (Bronze -> Silver Quarantine Engine)
-----------------------------------------------------
Validates raw Bronze transaction payloads against explicit schema, range,
uniqueness, and domain rules. Invalid records are isolated into a structured
quarantine list with exact failure reasons.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

ALLOWED_CITIES = {"Bogota", "Medellin", "Cali", "Barranquilla", "Bucaramanga"}
ALLOWED_CHANNELS = {"E-Commerce", "Mobile App", "B2B Corporate", "POS Retail"}
ALLOWED_CURRENCIES = {"COP"}


@dataclass(frozen=True)
class CleanTransaction:
    tx_id: str
    tx_timestamp: str
    customer_id: str
    customer_name: str
    home_city: str
    tx_city: str
    channel: str
    product_sku: str
    product_name: str
    category: str
    quantity: int
    amount_cop: float
    cost_cop: float
    gross_margin_cop: float
    currency: str
    is_new_device: bool
    velocity_1h: int


@dataclass(frozen=True)
class QuarantinedRecord:
    tx_id: str
    rule_failed: str
    reason: str
    raw_payload: dict[str, Any]


@dataclass(frozen=True)
class QualityReport:
    valid_records: list[CleanTransaction]
    quarantined_records: list[QuarantinedRecord]
    total_bronze: int
    dq_health_score_pct: float
    rule_breakdown: dict[str, int]


class DataQualityGate:
    """Enforces strict data quality contracts before Silver/Gold promotion."""

    def evaluate(self, raw_records: list[dict[str, Any]]) -> QualityReport:
        valid: list[CleanTransaction] = []
        quarantined: list[QuarantinedRecord] = []
        seen_tx_ids: set[str] = set()
        rule_counts: dict[str, int] = {}

        def reject(tx_id: str, rule: str, reason: str, row: dict[str, Any]) -> None:
            quarantined.append(
                QuarantinedRecord(
                    tx_id=tx_id or "UNKNOWN",
                    rule_failed=rule,
                    reason=reason,
                    raw_payload=dict(row),
                )
            )
            rule_counts[rule] = rule_counts.get(rule, 0) + 1

        for row in raw_records:
            tx_id = str(row.get("tx_id") or "").strip()
            customer_id = str(row.get("customer_id") or "").strip()
            customer_name = str(row.get("customer_name") or customer_id).strip()
            home_city = str(row.get("home_city") or "").strip()
            tx_city = str(row.get("tx_city") or "").strip()
            channel = str(row.get("channel") or "").strip()
            sku = str(row.get("product_sku") or "").strip()
            prod_name = str(row.get("product_name") or sku).strip()
            category = str(row.get("category") or "").strip()
            currency = str(row.get("currency") or "").strip().upper()
            ts_raw = str(row.get("tx_timestamp") or "").strip()

            if not all([tx_id, customer_id, home_city, tx_city, channel, sku, category, ts_raw]):
                reject(tx_id, "REQUIRED_FIELDS", "Missing one or more required string fields.", row)
                continue

            if tx_id in seen_tx_ids:
                reject(tx_id, "UNIQUE_TX_ID", f"Duplicate tx_id '{tx_id}' detected.", row)
                continue

            try:
                datetime.fromisoformat(ts_raw)
            except ValueError:
                reject(tx_id, "VALID_TIMESTAMP", f"Invalid ISO-8601 timestamp '{ts_raw}'.", row)
                continue

            if tx_city not in ALLOWED_CITIES or home_city not in ALLOWED_CITIES:
                reject(tx_id, "ALLOWED_CITY", f"City '{tx_city}' / '{home_city}' outside Colombia domain.", row)
                continue

            if channel not in ALLOWED_CHANNELS:
                reject(tx_id, "ALLOWED_CHANNEL", f"Unsupported channel '{channel}'.", row)
                continue

            if currency not in ALLOWED_CURRENCIES:
                reject(tx_id, "ALLOWED_CURRENCY", f"Unsupported currency '{currency}'.", row)
                continue

            try:
                qty = int(row["quantity"])
                amount = round(float(row["amount_cop"]), 2)
                cost = round(float(row["cost_cop"]), 2)
                velocity = max(1, int(row.get("velocity_1h", 1)))
            except (KeyError, TypeError, ValueError):
                reject(tx_id, "NUMERIC_TYPES", "Non-numeric quantity, amount, cost, or velocity.", row)
                continue

            if qty <= 0:
                reject(tx_id, "POSITIVE_QUANTITY", f"Quantity {qty} must be > 0.", row)
                continue

            if amount <= 0:
                reject(tx_id, "POSITIVE_AMOUNT", f"Amount {amount} must be > 0.", row)
                continue

            if cost < 0 or cost >= amount:
                reject(tx_id, "MARGIN_SANITY", f"Cost {cost} must be >= 0 and < amount {amount}.", row)
                continue

            seen_tx_ids.add(tx_id)
            valid.append(
                CleanTransaction(
                    tx_id=tx_id,
                    tx_timestamp=ts_raw,
                    customer_id=customer_id,
                    customer_name=customer_name,
                    home_city=home_city,
                    tx_city=tx_city,
                    channel=channel,
                    product_sku=sku,
                    product_name=prod_name,
                    category=category,
                    quantity=qty,
                    amount_cop=amount,
                    cost_cop=cost,
                    gross_margin_cop=round(amount - cost, 2),
                    currency=currency,
                    is_new_device=bool(row.get("is_new_device", False)),
                    velocity_1h=velocity,
                )
            )

        total = len(raw_records)
        score = round(100.0 * len(valid) / max(1, total), 2)
        return QualityReport(
            valid_records=valid,
            quarantined_records=quarantined,
            total_bronze=total,
            dq_health_score_pct=score,
            rule_breakdown=rule_counts,
        )
