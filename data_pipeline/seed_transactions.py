"""
Deterministic Transaction Dataset Generator for RetailGuard AI
--------------------------------------------------------------
Produces realistic Colombian E-Commerce & Fintech transactions across
multiple cities, channels, and categories, injecting intentional fraud
patterns and dirty Data Quality rows for end-to-end Medallion validation.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import random
from typing import Any

CITIES: list[dict[str, str]] = [
    {"city": "Bogota", "region": "Andina"},
    {"city": "Medellin", "region": "Andina"},
    {"city": "Cali", "region": "Pacifica"},
    {"city": "Barranquilla", "region": "Caribe"},
    {"city": "Bucaramanga", "region": "Andina"},
]

CHANNELS: list[str] = ["E-Commerce", "Mobile App", "B2B Corporate", "POS Retail"]

PRODUCTS: list[dict[str, Any]] = [
    {"sku": "SKU-EL-01", "name": "Laptop Pro 14", "category": "Electronics", "base_cop": 3400000, "margin": 0.28},
    {"sku": "SKU-EL-02", "name": "Monitor 4K 27in", "category": "Electronics", "base_cop": 1550000, "margin": 0.30},
    {"sku": "SKU-EL-03", "name": "Noise-Cancel Headset", "category": "Electronics", "base_cop": 480000, "margin": 0.36},
    {"sku": "SKU-CH-01", "name": "Edge AI Mini Server", "category": "Cloud Hardware", "base_cop": 4200000, "margin": 0.32},
    {"sku": "SKU-CH-02", "name": "NVMe NAS Storage 8TB", "category": "Cloud Hardware", "base_cop": 2650000, "margin": 0.31},
    {"sku": "SKU-CH-03", "name": "Managed WiFi6 Router", "category": "Cloud Hardware", "base_cop": 790000, "margin": 0.35},
    {"sku": "SKU-HO-01", "name": "Ergonomic Chair Pro", "category": "Home Office", "base_cop": 980000, "margin": 0.42},
    {"sku": "SKU-HO-02", "name": "Standing Desk Dual", "category": "Home Office", "base_cop": 1450000, "margin": 0.39},
    {"sku": "SKU-HO-03", "name": "Mechanical Keyboard", "category": "Home Office", "base_cop": 340000, "margin": 0.45},
    {"sku": "SKU-FN-01", "name": "Fintech API Suite Yr", "category": "Fintech Services", "base_cop": 2900000, "margin": 0.72},
    {"sku": "SKU-FN-02", "name": "Payment Gateway Pack", "category": "Fintech Services", "base_cop": 1250000, "margin": 0.68},
    {"sku": "SKU-FN-03", "name": "KYC Fraud Shield Addon", "category": "Fintech Services", "base_cop": 1850000, "margin": 0.74},
    {"sku": "SKU-AC-01", "name": "USB-C Dock 12-in-1", "category": "Accessories", "base_cop": 260000, "margin": 0.50},
    {"sku": "SKU-AC-02", "name": "4K Streaming Webcam", "category": "Accessories", "base_cop": 310000, "margin": 0.48},
    {"sku": "SKU-AC-03", "name": "NVMe Enclosure Pro", "category": "Accessories", "base_cop": 195000, "margin": 0.52},
]


def generate_dataset(seed: int = 42, n_valid: int = 200) -> list[dict[str, Any]]:
    """Generate deterministic Colombian E-Commerce & Fintech raw transactions."""
    rng = random.Random(seed)
    base_time = datetime(2026, 12, 1, 14, 0, 0, tzinfo=timezone.utc)

    customers = [
        {
            "customer_id": f"CUST-{i:03d}",
            "name": f"Cliente {i:03d}",
            "home_city": CITIES[i % len(CITIES)]["city"],
            "segment_seed": i % 5,
        }
        for i in range(1, 41)
    ]

    records: list[dict[str, Any]] = []

    for idx in range(1, n_valid + 1):
        cust = customers[rng.randrange(len(customers))]
        prod = PRODUCTS[rng.randrange(len(PRODUCTS))]
        channel = CHANNELS[rng.randrange(len(CHANNELS))]
        qty = rng.choice([1, 1, 1, 2, 2, 3])
        days_ago = rng.randint(0, 85)
        hour = rng.randint(8, 22)

        # Inject dormant customers for RFM At-Risk / Hibernating segments
        if cust["segment_seed"] == 4:
            days_ago = rng.randint(48, 88)

        tx_city = cust["home_city"]
        is_new_device = rng.random() < 0.08
        velocity_1h = rng.choice([1, 1, 1, 2])
        price_factor = rng.uniform(0.92, 1.08)

        # Inject realistic fraud scenarios (~9% of valid rows)
        if idx % 14 == 0:
            # High-ticket night fraud with geo-mismatch + new device + velocity burst
            hour = rng.choice([1, 2, 3, 4])
            days_ago = rng.randint(0, 10)
            alt_cities = [c["city"] for c in CITIES if c["city"] != cust["home_city"]]
            tx_city = rng.choice(alt_cities)
            is_new_device = True
            velocity_1h = rng.randint(4, 7)
            price_factor = rng.uniform(2.6, 3.6)
            channel = rng.choice(["E-Commerce", "Mobile App"])
        elif idx % 23 == 0:
            # Medium-high review alert
            alt_cities = [c["city"] for c in CITIES if c["city"] != cust["home_city"]]
            tx_city = rng.choice(alt_cities)
            velocity_1h = 3
            price_factor = rng.uniform(1.6, 2.2)

        amount_cop = round(prod["base_cop"] * qty * price_factor, 2)
        cost_cop = round(prod["base_cop"] * qty * (1.0 - prod["margin"]), 2)
        if cost_cop >= amount_cop:
            cost_cop = round(amount_cop * 0.65, 2)

        tx_dt = (base_time - timedelta(days=days_ago)).replace(hour=hour, minute=rng.randint(0, 59))

        records.append(
            {
                "tx_id": f"TX-{20260000 + idx}",
                "tx_timestamp": tx_dt.isoformat(timespec="seconds"),
                "customer_id": cust["customer_id"],
                "customer_name": cust["name"],
                "home_city": cust["home_city"],
                "tx_city": tx_city,
                "channel": channel,
                "product_sku": prod["sku"],
                "product_name": prod["name"],
                "category": prod["category"],
                "quantity": qty,
                "amount_cop": amount_cop,
                "cost_cop": cost_cop,
                "currency": "COP",
                "is_new_device": is_new_device,
                "velocity_1h": velocity_1h,
            }
        )

    # Inject 12 intentional dirty Data Quality rows for the DQ Gate
    dirty_rows: list[dict[str, Any]] = [
        {**records[0], "tx_id": records[0]["tx_id"]},  # Duplicate tx_id
        {**records[1], "tx_id": records[1]["tx_id"]},  # Duplicate tx_id
        {**records[2], "tx_id": "TX-DIRTY-001", "amount_cop": -450000.0},  # Negative amount
        {**records[3], "tx_id": "TX-DIRTY-002", "amount_cop": 0.0},  # Zero amount
        {**records[4], "tx_id": "TX-DIRTY-003", "cost_cop": 99999999.0},  # Cost exceeds revenue
        {**records[5], "tx_id": "TX-DIRTY-004", "customer_id": ""},  # Missing customer_id
        {**records[6], "tx_id": "TX-DIRTY-005", "tx_city": "Atlantis"},  # Invalid city
        {**records[7], "tx_id": "TX-DIRTY-006", "channel": "Telepathy"},  # Invalid channel
        {**records[8], "tx_id": "TX-DIRTY-007", "currency": "BTC"},  # Invalid currency
        {**records[9], "tx_id": "TX-DIRTY-008", "tx_timestamp": "not-a-timestamp"},  # Bad timestamp
        {**records[10], "tx_id": "TX-DIRTY-009", "quantity": 0},  # Zero quantity
        {**records[11], "tx_id": "", "amount_cop": 500000.0},  # Missing tx_id
    ]

    return records + dirty_rows
