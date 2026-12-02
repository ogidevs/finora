"""Locust 2.31 load-testing script

Benchmarks I/O-oriented transactional and analytical endpoints under concurrent load
while intentionally excluding sequential CPU-bound endpoints (POST /api/receipts/scan
and POST /api/assistant/chat):
  - GET /api/transactions/
  - GET /api/accounts/
  - GET /api/analytics/summary
  - GET /api/analytics/trends

Authentication uses Finora's Double Token Cookie Flow (POST /api/auth/login),
which sets HttpOnly access_token and refresh_token cookies automatically stored
by Locust's HTTP session for each simulated user.

Prerequisites (install separately when ready to run benchmarks):
    uv pip install "locust==2.31.*"

Example execution matching Section 9.5 (50 concurrent users for 5 minutes):
    locust -f backend/scripts/locustfile.py \
        --host http://localhost:8000 \
        --users 50 \
        --spawn-rate 10 \
        --run-time 5m \
        --headless

Environment variables (optional):
    FINORA_LOAD_USER     Username or email (default: student_demo)
    FINORA_LOAD_EMAIL    Fallback email for auto-register (default: student@university.edu)
    FINORA_LOAD_PASS     Password (default: Password123!)
    FINORA_LOAD_YEAR     Target year for monthly queries (default: 2026)
"""

from __future__ import annotations

import os
import random

from locust import HttpUser, between, task


DEMO_USERNAME = os.getenv("FINORA_LOAD_USER", "student_demo")
DEMO_EMAIL = os.getenv("FINORA_LOAD_EMAIL", "student@university.edu")
DEMO_PASSWORD = os.getenv("FINORA_LOAD_PASS", "Password123!")
TARGET_YEAR = int(os.getenv("FINORA_LOAD_YEAR", "2026"))


class FinoraApiUser(HttpUser):
    """Simulated authenticated Finora web client hitting read/analytics REST routes."""

    wait_time = between(0.05, 0.2)

    def on_start(self) -> None:
        """Authenticate via POST /api/auth/login to acquire HttpOnly JWT cookies."""
        self._authenticate()

    def _authenticate(self) -> None:
        with self.client.post(
            "/api/auth/login",
            json={"username": DEMO_USERNAME, "password": DEMO_PASSWORD},
            name="/api/auth/login",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
                return
            # Fall back to registering the demo user once on a fresh database
            if resp.status_code in (400, 401):
                reg = self.client.post(
                    "/api/auth/register",
                    json={
                        "username": DEMO_USERNAME,
                        "email": DEMO_EMAIL,
                        "password": DEMO_PASSWORD,
                    },
                    name="/api/auth/register",
                )
                if reg.status_code in (200, 201):
                    resp.success()
                    return
            resp.failure(f"Auth failed with HTTP {resp.status_code}")

    def _get_with_refresh(self, path: str, *, name: str, params: dict | None = None) -> None:
        """Execute GET request; silently rotate session on 401 via POST /api/auth/refresh."""
        with self.client.get(path, params=params, name=name, catch_response=True) as resp:
            if resp.status_code == 200:
                resp.success()
                return
            if resp.status_code == 401:
                refresh = self.client.post("/api/auth/refresh", name="/api/auth/refresh")
                if refresh.status_code == 200:
                    retry = self.client.get(path, params=params, name=name)
                    if retry.status_code == 200:
                        resp.success()
                        return
                self._authenticate()
            resp.failure(f"HTTP {resp.status_code} on {name}")

    @task(4)
    def get_transactions_feed(self) -> None:
        """GET /api/transactions — monthly transaction feed (primary dashboard view)."""
        month = random.randint(1, 12)
        self._get_with_refresh(
            "/api/transactions/",
            name="GET /api/transactions",
            params={"period": "month", "month": month, "year": TARGET_YEAR},
        )

    @task(2)
    def get_accounts(self) -> None:
        """GET /api/accounts — account list with dynamic SQL balance calculation."""
        self._get_with_refresh(
            "/api/accounts/",
            name="GET /api/accounts",
        )

    @task(3)
    def get_analytics_summary(self) -> None:
        """GET /api/analytics/summary — category breakdown aggregation."""
        month = random.randint(1, 12)
        self._get_with_refresh(
            "/api/analytics/summary",
            name="GET /api/analytics/summary",
            params={"period": "month", "month": month, "year": TARGET_YEAR},
        )

    @task(2)
    def get_analytics_trends(self) -> None:
        """GET /api/analytics/trends — 12-month comparative income/expense trends."""
        self._get_with_refresh(
            "/api/analytics/trends",
            name="GET /api/analytics/trends",
            params={"months_limit": 12},
        )
