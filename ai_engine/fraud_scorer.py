"""
Explainable AI Fraud & Risk Scoring Engine
------------------------------------------
Scores Colombian E-Commerce & Fintech transactions on a 0-100 risk scale,
returning the risk tier (LOW/MEDIUM/HIGH/CRITICAL), recommended decision
(ALLOW/REVIEW/BLOCK), and weighted human-readable explainability factors.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

CATEGORY_BASELINE_COP: dict[str, float] = {
    "Electronics": 2_400_000.0,
    "Cloud Hardware": 2_800_000.0,
    "Home Office": 1_200_000.0,
    "Fintech Services": 2_100_000.0,
    "Accessories": 350_000.0,
}


@dataclass(frozen=True)
class RiskFactor:
    signal: str
    points: int
    detail: str


@dataclass(frozen=True)
class FraudAssessment:
    tx_id: str
    risk_score: int
    risk_tier: str
    decision: str
    factors: list[RiskFactor]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tx_id": self.tx_id,
            "risk_score": self.risk_score,
            "risk_tier": self.risk_tier,
            "decision": self.decision,
            "factors": [asdict(f) for f in self.factors],
        }


class ExplainableFraudScorer:
    """Weighted, transparent fraud risk scorer for batch and real-time inference."""

    def score_transaction(self, tx: dict[str, Any]) -> FraudAssessment:
        tx_id = str(tx.get("tx_id") or "LIVE-TX")
        amount = float(tx.get("amount_cop", 0.0))
        category = str(tx.get("category") or "Electronics")
        home_city = str(tx.get("home_city") or "")
        tx_city = str(tx.get("tx_city") or "")
        channel = str(tx.get("channel") or "E-Commerce")
        is_new_device = bool(tx.get("is_new_device", False))
        velocity_1h = max(1, int(tx.get("velocity_1h", 1)))

        hour = self._extract_hour(tx)
        factors: list[RiskFactor] = []

        # 1. High-ticket anomaly vs category baseline (0..30 pts)
        baseline = CATEGORY_BASELINE_COP.get(category, 1_800_000.0)
        ratio = amount / max(1.0, baseline)
        if ratio >= 3.0:
            factors.append(RiskFactor("HIGH_TICKET_OUTLIER", 30, f"Amount is {ratio:.1f}x above {category} baseline."))
        elif ratio >= 1.8:
            factors.append(RiskFactor("ELEVATED_TICKET", 16, f"Amount is {ratio:.1f}x above {category} baseline."))

        # 2. 1-hour customer velocity burst (0..28 pts)
        if velocity_1h >= 5:
            factors.append(RiskFactor("VELOCITY_BURST", 28, f"{velocity_1h} transactions in 1 hour window."))
        elif velocity_1h >= 3:
            factors.append(RiskFactor("VELOCITY_ELEVATED", 16, f"{velocity_1h} transactions in 1 hour window."))

        # 3. Geo-mismatch between home city and tx city (0..18 pts)
        if home_city and tx_city and home_city.lower() != tx_city.lower():
            factors.append(RiskFactor("GEO_MISMATCH", 18, f"Home city '{home_city}' differs from tx city '{tx_city}'."))

        # 4. Untrusted / unrecognized device (0..15 pts)
        if is_new_device:
            factors.append(RiskFactor("NEW_DEVICE", 15, "Transaction initiated from an unrecognized device fingerprint."))

        # 5. Late-night high-risk time window 00:00..05:00 (0..12 pts)
        if 0 <= hour <= 5 and ratio >= 1.2:
            factors.append(RiskFactor("NIGHT_WINDOW", 12, f"High-value activity at {hour:02d}:00 UTC."))

        # 6. Digital channel exposure when combined with other signals (0..8 pts)
        if channel in ("E-Commerce", "Mobile App") and len(factors) >= 2:
            factors.append(RiskFactor("CARD_NOT_PRESENT", 8, f"Remote '{channel}' channel combined with risk signals."))

        raw_score = sum(f.points for f in factors)
        score = min(100, max(0, raw_score))

        if score >= 75:
            tier, decision = "CRITICAL", "BLOCK"
        elif score >= 55:
            tier, decision = "HIGH", "REVIEW"
        elif score >= 30:
            tier, decision = "MEDIUM", "REVIEW"
        else:
            tier, decision = "LOW", "ALLOW"

        return FraudAssessment(
            tx_id=tx_id,
            risk_score=score,
            risk_tier=tier,
            decision=decision,
            factors=factors,
        )

    @staticmethod
    def _extract_hour(tx: dict[str, Any]) -> int:
        if "hour_utc" in tx and tx["hour_utc"] is not None:
            return int(tx["hour_utc"]) % 24
        ts = str(tx.get("tx_timestamp") or "")
        if ts:
            try:
                return datetime.fromisoformat(ts).hour
            except ValueError:
                pass
        return 14
