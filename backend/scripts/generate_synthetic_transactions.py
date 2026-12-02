"""Synthetic 24-month household transaction generator.

By default produces 24 consecutive months and exactly 1,840 transactions, modeling:
  - Regular monthly income (salary with mild inflation drift, freelance, interest)
  - Deterministic fixed monthly expenses (rent, utilities, internet, transit, subscriptions)
  - Monthly internal transfers (dedicated savings + spending card top-up)
  - Seasonal spending surges in August (summer vacation) and December/January (winter holidays)
  - Daily stochastic variable spending (groceries, cafes, delivery, fuel, taxi, pharmacy, fun)
  - Occasional realistic one-off outliers (vehicle service, electronics)

Usage:
    python backend/scripts/generate_synthetic_transactions.py
    python backend/scripts/generate_synthetic_transactions.py --months 24 --target-count 1840 --output sample_data/transactions_24m_1840.json
"""

from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple


VARIABLE_EXPENSE_PROFILES: List[Tuple[int, str, str, str, Tuple[float, float], List[str]]] = [
    # (weight, category, account, tag, (min_eur, max_eur), merchant_notes)
    (34, "Groceries", "Card", "food", (7.5, 42.0), ["Maxi", "Lidl", "Idea", "Univerexport", "Aroma", "DM Market"]),
    (20, "Restaurants & Cafes", "Card", "food", (4.5, 24.0), ["Kafeterija", "Pizzeria Napoli", "Walter", "Bistro Grad", "Coffee Dream"]),
    (9, "Food Delivery", "Card", "food", (7.5, 19.0), ["Wolt", "Glovo"]),
    (8, "Fuel", "Card", "car", (22.0, 52.0), ["NIS Petrol", "OMV", "MOL", "EKO"]),
    (7, "Pharmacy & Health", "Card", "health", (6.0, 28.0), ["Benu Pharmacy", "Lilly Drogerie", "Dr.Max", "Pharmacy - vitamins"]),
    (6, "Cinema & Concerts", "Card", "fun", (7.0, 26.0), ["Cineplexx", "MTS Dvorana", "Concert tickets", "Theater"]),
    (5, "Taxi", "Card", "transport", (4.0, 14.0), ["Yandex Go", "Pink Taxi", "CarGo"]),
    (5, "Clothing", "Card", "shopping", (16.0, 78.0), ["Zara", "H&M", "Sport Vision", "Fashion&Friends"]),
    (4, "Hobbies", "Card", "fun", (10.0, 38.0), ["Gym membership", "Books - Laguna", "Sports gear", "Board games"]),
    (2, "Shopping & Lifestyle", "Card", "shopping", (12.0, 48.0), ["IKEA", "Home decor", "Gift shop"]),
]

SEASONAL_MULTIPLIERS: Dict[int, float] = {
    1: 1.12,   # Winter holidays carryover
    2: 0.94,
    3: 0.98,
    4: 1.00,
    5: 1.02,
    6: 1.05,
    7: 1.08,
    8: 1.24,   # Summer vacation peak
    9: 0.97,
    10: 0.96,
    11: 1.03,
    12: 1.22,  # Winter holiday peak
}


def _iter_months(start_year: int, start_month: int, months: int) -> List[Tuple[int, int]]:
    result: List[Tuple[int, int]] = []
    year, month = start_year, start_month
    for _ in range(months):
        result.append((year, month))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return result


def _tx(
    tx_date: dt.date,
    tx_type: str,
    amount: float,
    currency: str,
    account: str,
    note: str,
    tag: str,
    category: str | None = None,
    to_account: str | None = None,
) -> Dict[str, Any]:
    record: Dict[str, Any] = {
        "date": tx_date.isoformat(),
        "type": tx_type,
        "amount": round(max(amount, 1.0), 2),
        "currency": currency,
        "account": account,
    }
    if tx_type == "TRANSFER":
        record["to_account"] = to_account or "Savings"
    else:
        record["category"] = category or "Groceries"
    record["note"] = note
    record["tag"] = tag
    return record


def generate_transactions(
    start_year: int = 2025,
    start_month: int = 1,
    months: int = 24,
    target_count: int = 1840,
    currency: str = "EUR",
    seed: int = 42,
) -> List[Dict[str, Any]]:
    if months < 1:
        raise ValueError("months must be >= 1")

    rng = random.Random(seed)
    month_list = _iter_months(start_year, start_month, months)

    # Distribute target_count smoothly across months with mild realistic monthly jitter
    base_per_month = target_count // months
    remainder = target_count % months
    monthly_quotas = [base_per_month + (1 if i < remainder else 0) for i in range(months)]

    # Apply mild zero-sum seasonal/random count variation (+/- 4 transactions)
    for i in range(0, months - 1, 2):
        delta = rng.randint(-3, 3)
        if monthly_quotas[i] + delta >= 15 and monthly_quotas[i + 1] - delta >= 15:
            monthly_quotas[i] += delta
            monthly_quotas[i + 1] -= delta

    weights = [p[0] for p in VARIABLE_EXPENSE_PROFILES]
    all_transactions: List[Dict[str, Any]] = []

    for idx, ((year, month), quota) in enumerate(zip(month_list, monthly_quotas)):
        days_in_month = calendar.monthrange(year, month)[1]
        inflation_factor = 1.0 + (idx * 0.0028)  # ~3.4% annual drift
        seasonal_factor = SEASONAL_MULTIPLIERS.get(month, 1.0)
        month_txs: List[Dict[str, Any]] = []

        # 1. Regular monthly income
        salary = 2400.0 * (1.0 + (idx // 12) * 0.05)
        month_txs.append(
            _tx(
                dt.date(year, month, 1),
                "INCOME",
                salary,
                currency,
                "Bank",
                "Monthly paycheck",
                "salary",
                category="Monthly Salary",
            )
        )

        # Occasional freelance income (~45% of months)
        if rng.random() < 0.45:
            month_txs.append(
                _tx(
                    dt.date(year, month, rng.randint(12, 24)),
                    "INCOME",
                    rng.uniform(220.0, 620.0) * inflation_factor,
                    currency,
                    "Bank",
                    rng.choice(["Freelance web sprint", "Consulting invoice", "Side project milestone"]),
                    "freelance",
                    category="Freelance & Projects",
                )
            )

        # Quarterly savings interest
        if month in (3, 6, 9, 12):
            month_txs.append(
                _tx(
                    dt.date(year, month, days_in_month),
                    "INCOME",
                    rng.uniform(18.0, 42.0),
                    currency,
                    "Savings",
                    "Quarterly savings interest",
                    "savings",
                    category="Investment & Interest",
                )
            )

        # 2. Internal monthly transfers (savings + card top-up)
        savings_transfer = round(rng.uniform(260.0, 360.0), 2)
        month_txs.append(
            _tx(
                dt.date(year, month, 2),
                "TRANSFER",
                savings_transfer,
                currency,
                "Bank",
                "Monthly savings allocation",
                "savings",
                to_account="Savings",
            )
        )
        month_txs.append(
            _tx(
                dt.date(year, month, 2),
                "TRANSFER",
                round(1050.0 * inflation_factor, 2),
                currency,
                "Bank",
                "Top up card for monthly spending",
                "transfer",
                to_account="Card",
            )
        )

        # 3. Deterministic fixed monthly expenses
        rent_amount = 650.0 * (1.0 + (idx // 12) * 0.04)
        utility_season = 1.25 if month in (12, 1, 2) else (1.12 if month in (7, 8) else 0.95)
        month_txs.extend(
            [
                _tx(
                    dt.date(year, month, 3),
                    "EXPENSE",
                    rent_amount,
                    currency,
                    "Bank",
                    "Apartment rent",
                    "home",
                    category="Rent",
                ),
                _tx(
                    dt.date(year, month, 10),
                    "EXPENSE",
                    rng.uniform(82.0, 108.0) * utility_season * inflation_factor,
                    currency,
                    "Bank",
                    "Electricity, water & heating",
                    "bills",
                    category="Electricity & Water",
                ),
                _tx(
                    dt.date(year, month, 12),
                    "EXPENSE",
                    42.0 * inflation_factor,
                    currency,
                    "Bank",
                    "Fiber internet & mobile plan",
                    "bills",
                    category="Internet & Mobile",
                ),
                _tx(
                    dt.date(year, month, 1),
                    "EXPENSE",
                    30.0 * inflation_factor,
                    currency,
                    "Card",
                    "Monthly transit pass",
                    "transport",
                    category="Public Transit",
                ),
                _tx(
                    dt.date(year, month, 5),
                    "EXPENSE",
                    11.99,
                    currency,
                    "Card",
                    "Netflix subscription",
                    "subscriptions",
                    category="Streaming Subscriptions",
                ),
                _tx(
                    dt.date(year, month, 18),
                    "EXPENSE",
                    6.49,
                    currency,
                    "Card",
                    "Spotify Premium",
                    "subscriptions",
                    category="Streaming Subscriptions",
                ),
            ]
        )

        # 4. Seasonal & occasional realistic outliers (vacation, holidays, car/electronics)
        if month == 8:
            month_txs.append(
                _tx(
                    dt.date(year, month, rng.randint(8, 20)),
                    "EXPENSE",
                    rng.uniform(280.0, 480.0) * inflation_factor,
                    currency,
                    "Card",
                    "Summer vacation accommodation & travel",
                    "vacation",
                    category="Shopping & Lifestyle",
                )
            )
        if month == 12:
            month_txs.append(
                _tx(
                    dt.date(year, month, rng.randint(15, 26)),
                    "EXPENSE",
                    rng.uniform(160.0, 290.0) * inflation_factor,
                    currency,
                    "Card",
                    "New Year holiday gifts",
                    "gifts",
                    category="Shopping & Lifestyle",
                )
            )
        if idx in (5, 16):  # Vehicle service outlier (~once per year)
            month_txs.append(
                _tx(
                    dt.date(year, month, rng.randint(10, 22)),
                    "EXPENSE",
                    rng.uniform(190.0, 340.0) * inflation_factor,
                    currency,
                    "Card",
                    "Annual car service & registration",
                    "car",
                    category="Vehicle Service",
                )
            )
        if idx in (10, 21):  # Electronics / home appliance outlier
            month_txs.append(
                _tx(
                    dt.date(year, month, rng.randint(12, 25)),
                    "EXPENSE",
                    rng.uniform(180.0, 360.0) * inflation_factor,
                    currency,
                    "Card",
                    rng.choice(["Gigatron - monitor upgrade", "Tehnomanija - kitchen appliance"]),
                    "shopping",
                    category="Electronics",
                )
            )

        # 5. Fill remaining monthly quota with daily stochastic variable expenses
        remaining = max(quota - len(month_txs), 0)
        for _ in range(remaining):
            _, cat, acc, tag, (lo, hi), notes = rng.choices(
                VARIABLE_EXPENSE_PROFILES, weights=weights, k=1
            )[0]
            # Log-normal-like right-skewed spend clamped to realistic range
            raw_amt = rng.triangular(lo, hi, lo + (hi - lo) * 0.35)
            amt = raw_amt * inflation_factor * seasonal_factor
            day = rng.randint(1, days_in_month)
            month_txs.append(
                _tx(
                    dt.date(year, month, day),
                    "EXPENSE",
                    amt,
                    currency,
                    acc,
                    rng.choice(notes),
                    tag,
                    category=cat,
                )
            )

        all_transactions.extend(month_txs)

    # Guarantee exact target_count if fixed+outliers exceeded quota on any tiny custom target
    if len(all_transactions) > target_count:
        all_transactions = all_transactions[:target_count]

    type_rank = {"INCOME": 0, "TRANSFER": 1, "EXPENSE": 2}
    all_transactions.sort(key=lambda t: (t["date"], type_rank.get(t["type"], 3)))
    return all_transactions


def write_dataset(transactions: List[Dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() == ".csv":
        fieldnames = ["date", "type", "amount", "currency", "account", "to_account", "category", "note", "tag"]
        with output_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in transactions:
                writer.writerow({k: row.get(k, "") for k in fieldnames})
    else:
        with output_path.open("w", encoding="utf-8") as f:
            json.dump(transactions, f, indent=2, ensure_ascii=False)
            f.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate synthetic multi-month household transactions for Finora evaluation."
    )
    parser.add_argument("--start-year", type=int, default=2025, help="Starting calendar year (default: 2025)")
    parser.add_argument("--start-month", type=int, default=1, choices=range(1, 13), help="Starting month 1-12 (default: 1)")
    parser.add_argument("--months", type=int, default=24, help="Number of consecutive months (default: 24)")
    parser.add_argument("--target-count", type=int, default=1840, help="Exact total transaction count (default: 1840)")
    parser.add_argument("--currency", type=str, default="EUR", help="Transaction currency code (default: EUR)")
    parser.add_argument("--seed", type=int, default=42, help="PRNG seed for reproducibility (default: 42)")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("sample_data/transactions_synthetic_24m_1840.json"),
        help="Output .json or .csv path (default: sample_data/transactions_synthetic_24m_1840.json)",
    )
    args = parser.parse_args()

    txs = generate_transactions(
        start_year=args.start_year,
        start_month=args.start_month,
        months=args.months,
        target_count=args.target_count,
        currency=args.currency.upper(),
        seed=args.seed,
    )
    write_dataset(txs, args.output)

    by_month: Dict[str, int] = {}
    exp_by_month: Dict[str, float] = {}
    for t in txs:
        ym = t["date"][:7]
        by_month[ym] = by_month.get(ym, 0) + 1
        if t["type"] == "EXPENSE":
            exp_by_month[ym] = exp_by_month.get(ym, 0.0) + float(t["amount"])

    avg_tx = len(txs) / len(by_month)
    avg_exp = sum(exp_by_month.values()) / len(exp_by_month)
    print(f"Generated {len(txs)} transactions across {len(by_month)} months -> {args.output}")
    print(f"Date range: {txs[0]['date']} .. {txs[-1]['date']}")
    print(f"Transactions/month: min={min(by_month.values())}, avg={avg_tx:.2f}, max={max(by_month.values())}")
    print(f"Monthly expense ({args.currency.upper()}): min={min(exp_by_month.values()):.2f}, avg={avg_exp:.2f}, max={max(exp_by_month.values()):.2f}")


if __name__ == "__main__":
    main()
