"""
Unit tests verifying fixes for:
1. Multi-tenant cache key isolation
2. Timezone-aware monthly boundary calculation (Europe/Paris, America/New_York, DST)
3. Exact Decimal monetary precision without IEEE-754 float drift
4. AsyncPG database URL normalization
"""
from datetime import datetime, timezone
from decimal import Decimal
import unittest

from app.core.database_pool import _to_asyncpg_url
from app.services.cache import build_revenue_cache_key
from app.services.reservations import (
    get_month_boundaries_in_timezone,
    quantize_currency,
)


class TestRevenueDashboardFixes(unittest.TestCase):
    def test_cache_key_isolates_tenants_and_periods(self):
        key_a = build_revenue_cache_key("tenant-a", "prop-001")
        key_b = build_revenue_cache_key("tenant-b", "prop-001")
        self.assertNotEqual(key_a, key_b)
        self.assertEqual(key_a, "revenue:tenant-a:prop-001:all")
        self.assertEqual(key_b, "revenue:tenant-b:prop-001:all")

        key_a_mar = build_revenue_cache_key("tenant-a", "prop-001", year=2024, month=3)
        key_a_feb = build_revenue_cache_key("tenant-a", "prop-001", year=2024, month=2)
        self.assertNotEqual(key_a_mar, key_a_feb)
        self.assertEqual(key_a_mar, "revenue:tenant-a:prop-001:2024-03")

    def test_paris_timezone_march_boundary_includes_res_tz_1(self):
        # res-tz-1: 2024-02-29 23:30:00+00 == 2024-03-01 00:30:00+01:00 in Europe/Paris
        res_tz_1 = datetime(2024, 2, 29, 23, 30, 0, tzinfo=timezone.utc)

        mar_start, mar_end = get_month_boundaries_in_timezone(2024, 3, "Europe/Paris")
        feb_start, feb_end = get_month_boundaries_in_timezone(2024, 2, "Europe/Paris")

        self.assertTrue(mar_start <= res_tz_1 < mar_end)
        self.assertFalse(feb_start <= res_tz_1 < feb_end)

        # Verify DST transition (Paris switches CET +01:00 -> CEST +02:00 on March 31, 2024)
        self.assertEqual(mar_start.utcoffset().total_seconds(), 3600)
        self.assertEqual(mar_end.utcoffset().total_seconds(), 7200)

    def test_new_york_timezone_boundary(self):
        # 2024-03-01 02:00:00+00 == 2024-02-29 21:00:00-05:00 in America/New_York (still Feb!)
        ny_late_feb = datetime(2024, 3, 1, 2, 0, 0, tzinfo=timezone.utc)
        feb_start, feb_end = get_month_boundaries_in_timezone(2024, 2, "America/New_York")
        mar_start, mar_end = get_month_boundaries_in_timezone(2024, 3, "America/New_York")

        self.assertTrue(feb_start <= ny_late_feb < feb_end)
        self.assertFalse(mar_start <= ny_late_feb < mar_end)

    def test_decimal_precision_no_subcent_drift(self):
        amounts = [Decimal("1250.000"), Decimal("333.333"), Decimal("333.333"), Decimal("333.334")]
        total = quantize_currency(sum(amounts, Decimal("0")))
        self.assertEqual(total, Decimal("2250.00"))
        self.assertEqual(f"{total:.2f}", "2250.00")

        # Classic IEEE-754 float trap: 1.005 * 100 == 100.49999999999999
        self.assertEqual(quantize_currency(Decimal("1.005")), Decimal("1.01"))

    def test_asyncpg_url_normalization(self):
        self.assertEqual(
            _to_asyncpg_url("postgresql://postgres:postgres@db:5432/propertyflow"),
            "postgresql+asyncpg://postgres:postgres@db:5432/propertyflow",
        )
        self.assertEqual(
            _to_asyncpg_url("postgres://user:pass@host:5432/db"),
            "postgresql+asyncpg://user:pass@host:5432/db",
        )
        self.assertEqual(
            _to_asyncpg_url("postgresql+asyncpg://user:pass@host:5432/db"),
            "postgresql+asyncpg://user:pass@host:5432/db",
        )


if __name__ == "__main__":
    unittest.main()
