"""
RFM Customer Segmentation & Churn Risk Analyzer
-----------------------------------------------
Computes Recency, Frequency, and Monetary metrics from validated Gold
transactions, assigning actionable RFM segments and churn probabilities.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class CustomerRFM:
    customer_id: str
    customer_name: str
    home_city: str
    recency_days: int
    frequency: int
    monetary_cop: float
    rfm_segment: str
    churn_probability: float
    recommended_action: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RFMChurnAnalyzer:
    """Computes customer RFM scores and churn risk tiers."""

    def analyze(self, clean_transactions: list[dict[str, Any]], reference_dt: datetime | None = None) -> list[CustomerRFM]:
        if not clean_transactions:
            return []

        dates = [datetime.fromisoformat(str(t["tx_timestamp"])) for t in clean_transactions]
        ref = reference_dt or max(dates)

        grouped: dict[str, dict[str, Any]] = {}
        for tx in clean_transactions:
            cid = str(tx["customer_id"])
            dt = datetime.fromisoformat(str(tx["tx_timestamp"]))
            entry = grouped.setdefault(
                cid,
                {
                    "customer_name": str(tx["customer_name"]),
                    "home_city": str(tx["home_city"]),
                    "last_dt": dt,
                    "frequency": 0,
                    "monetary_cop": 0.0,
                },
            )
            if dt > entry["last_dt"]:
                entry["last_dt"] = dt
            entry["frequency"] += 1
            entry["monetary_cop"] += float(tx["amount_cop"])

        results: list[CustomerRFM] = []
        for cid, data in sorted(grouped.items()):
            recency = max(0, (ref - data["last_dt"]).days)
            freq = int(data["frequency"])
            monetary = round(float(data["monetary_cop"]), 2)

            if recency <= 15 and freq >= 5:
                seg = "Champions"
                churn = round(max(0.05, 0.08 + recency * 0.004), 2)
                action = "Invite to VIP Cloud/Fintech loyalty tier."
            elif recency <= 30 and freq >= 3:
                seg = "Loyal"
                churn = round(min(0.35, 0.14 + recency * 0.005), 2)
                action = "Upsell annual B2B or Cloud Hardware bundle."
            elif recency <= 45:
                seg = "Potential"
                churn = round(min(0.55, 0.25 + recency * 0.006), 2)
                action = "Send targeted cross-sell discount (10% COP)."
            elif recency <= 65:
                seg = "At-Risk"
                churn = round(min(0.82, 0.52 + (recency - 45) * 0.012), 2)
                action = "Trigger automated win-back campaign & advisor outreach."
            else:
                seg = "Hibernating"
                churn = round(min(0.96, 0.78 + (recency - 65) * 0.006), 2)
                action = "Re-activate with zero-fee Fintech trial & reactivation voucher."

            results.append(
                CustomerRFM(
                    customer_id=cid,
                    customer_name=data["customer_name"],
                    home_city=data["home_city"],
                    recency_days=recency,
                    frequency=freq,
                    monetary_cop=monetary,
                    rfm_segment=seg,
                    churn_probability=churn,
                    recommended_action=action,
                )
            )

        results.sort(key=lambda r: r.monetary_cop, reverse=True)
        return results
