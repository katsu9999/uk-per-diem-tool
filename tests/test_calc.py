"""Tests for the per-diem calculation engine (Step 2).

Golden fixtures based on HMRC EIM05250 rates (FY26) and HMRC May 2026
monthly exchange rates. See data/hmrc_rates_FY26.json and data/fx_rates_FY26.json.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.calc import (
    DailyLine,
    PerDiemResult,
    TripLeg,
    calculate_per_diem,
    expand_to_daily_entries,
    rate_band,
    trip_duration_hours,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def rates_db() -> dict:
    return json.loads((DATA_DIR / "hmrc_rates_FY26.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def fx_db() -> dict:
    return json.loads((DATA_DIR / "fx_rates_FY26.json").read_text(encoding="utf-8"))


class TestTripDurationHours:
    def test_simple_4_hour_trip(self) -> None:
        a = datetime(2026, 6, 2, 9, 0)
        d = datetime(2026, 6, 2, 13, 0)
        assert trip_duration_hours(a, d) == 4.0

    def test_multi_day_trip(self) -> None:
        a = datetime(2026, 6, 2, 14, 0)
        d = datetime(2026, 6, 6, 18, 0)
        assert trip_duration_hours(a, d) == 100.0

    def test_zero_duration(self) -> None:
        t = datetime(2026, 6, 2, 12, 0)
        assert trip_duration_hours(t, t) == 0.0

    def test_negative_raises(self) -> None:
        a = datetime(2026, 6, 2, 12, 0)
        d = datetime(2026, 6, 2, 10, 0)
        with pytest.raises(ValueError):
            trip_duration_hours(a, d)


class TestRateBand:
    @pytest.mark.parametrize(
        "hours,expected",
        [
            (0.0, "none"),
            (4.99, "none"),
            (5.0, "over_5h"),
            (9.99, "over_5h"),
            (10.0, "over_10h"),
            (23.99, "over_10h"),
            (24.0, "rate_24h"),
            (48.0, "rate_24h"),
        ],
    )
    def test_thresholds(self, hours: float, expected: str) -> None:
        assert rate_band(hours) == expected


class TestExpandToDailyEntries:
    def test_paris_5_days_4_nights_yields_4_full_chunks(self) -> None:
        leg = TripLeg(
            city="Paris",
            country="France",
            arrive=datetime(2026, 6, 2, 14, 0),
            depart=datetime(2026, 6, 6, 18, 0),
        )
        chunks = expand_to_daily_entries(leg)
        assert len(chunks) == 4
        for c in chunks:
            assert c.band == "rate_24h"
            assert c.includes_room is True
            assert c.hours == 24.0

    def test_brussels_day_trip_9h_yields_one_over_5h_no_room(self) -> None:
        leg = TripLeg(
            city="Brussels",
            country="Belgium",
            arrive=datetime(2026, 6, 2, 9, 0),
            depart=datetime(2026, 6, 2, 18, 0),
        )
        chunks = expand_to_daily_entries(leg)
        assert len(chunks) == 1
        assert chunks[0].band == "over_5h"
        assert chunks[0].includes_room is False

    def test_amsterdam_11h_yields_one_over_10h(self) -> None:
        # Netherlands has "Amsterdam (rates only apply to ...)" — but
        # we test the band logic by using a known city in another country
        # with similar pattern. Use Brussels duration 11h.
        leg = TripLeg(
            city="Brussels",
            country="Belgium",
            arrive=datetime(2026, 6, 2, 8, 0),
            depart=datetime(2026, 6, 2, 19, 0),
        )
        chunks = expand_to_daily_entries(leg)
        assert len(chunks) == 1
        assert chunks[0].band == "over_10h"
        assert chunks[0].includes_room is False

    def test_short_trip_under_5h_yields_no_chunks(self) -> None:
        leg = TripLeg(
            city="Brussels",
            country="Belgium",
            arrive=datetime(2026, 6, 2, 9, 0),
            depart=datetime(2026, 6, 2, 12, 0),
        )
        chunks = expand_to_daily_entries(leg)
        assert chunks == ()

    def test_one_night_under_24h_yields_one_residual_chunk(self) -> None:
        # Berlin Mon 16:00 → Tue 12:00 = 20h
        leg = TripLeg(
            city="Berlin",
            country="Germany",
            arrive=datetime(2026, 6, 2, 16, 0),
            depart=datetime(2026, 6, 3, 12, 0),
        )
        chunks = expand_to_daily_entries(leg)
        assert len(chunks) == 1
        assert chunks[0].band == "over_10h"
        assert chunks[0].includes_room is False
        assert chunks[0].hours == pytest.approx(20.0)

    def test_2_nights_plus_residual(self) -> None:
        # Mon 09:00 → Wed 19:00 = 58h → 2 full chunks + 10h residual
        leg = TripLeg(
            city="Tokyo",
            country="Japan",
            arrive=datetime(2026, 6, 2, 9, 0),
            depart=datetime(2026, 6, 4, 19, 0),
        )
        chunks = expand_to_daily_entries(leg)
        assert len(chunks) == 3
        assert chunks[0].band == "rate_24h"
        assert chunks[1].band == "rate_24h"
        assert chunks[2].band == "over_10h"
        assert chunks[0].includes_room is True
        assert chunks[1].includes_room is True
        assert chunks[2].includes_room is False


class TestCalculatePerDiem:
    def test_paris_golden_fixture(self, rates_db: dict, fx_db: dict) -> None:
        """Paris 2026-06-02 14:00 → 2026-06-06 18:00 (100h).

        Expected:
          - 4 full 24h chunks at rate_24h=117 + room=199.5 EUR
          - 4h residual < 5h → no extra
          - Total local: 4 × 316.5 = 1266 EUR
          - FX EUR May 2026: 1.1506 per GBP
          - Total GBP: 1266 / 1.1506 ≈ 1100.30
        """
        legs = [
            TripLeg(
                city="Paris",
                country="France",
                arrive=datetime(2026, 6, 2, 14, 0),
                depart=datetime(2026, 6, 6, 18, 0),
            )
        ]
        result = calculate_per_diem(legs, rates_db, fx_db)
        assert isinstance(result, PerDiemResult)
        assert len(result.lines) == 4
        assert all(line.currency == "EUR" for line in result.lines)
        assert all(line.fx_rate == 1.1506 for line in result.lines)
        assert all(line.subsistence_local == 117.0 for line in result.lines)
        assert all(line.room_local == 199.5 for line in result.lines)
        assert result.total_gbp == pytest.approx(1100.30, abs=0.05)

    def test_brussels_day_trip(self, rates_db: dict, fx_db: dict) -> None:
        """Brussels 9h day trip → over_5h=27 EUR → ≈23.47 GBP."""
        legs = [
            TripLeg(
                city="Brussels",
                country="Belgium",
                arrive=datetime(2026, 6, 2, 9, 0),
                depart=datetime(2026, 6, 2, 18, 0),
            )
        ]
        result = calculate_per_diem(legs, rates_db, fx_db)
        assert len(result.lines) == 1
        line = result.lines[0]
        assert line.band == "over_5h"
        assert line.subsistence_local == 27.0
        assert line.room_local == 0.0
        assert line.total_local == 27.0
        assert line.total_gbp == pytest.approx(27.0 / 1.1506, abs=0.01)

    def test_tokyo_jpy_conversion(self, rates_db: dict, fx_db: dict) -> None:
        """Tokyo 2 nights + 10h residual.

        Per night: rate_24h=11290.5 + room=18381.5 = 29672 JPY
        Residual 10h: over_10h=10534.5 JPY
        Total local: 2*29672 + 10534.5 = 69878.5 JPY
        FX JPY May 2026: 215.0285 → ≈325.00 GBP
        """
        legs = [
            TripLeg(
                city="Tokyo",
                country="Japan",
                arrive=datetime(2026, 6, 2, 9, 0),
                depart=datetime(2026, 6, 4, 19, 0),
            )
        ]
        result = calculate_per_diem(legs, rates_db, fx_db)
        assert len(result.lines) == 3
        total_local = sum(line.total_local for line in result.lines)
        assert total_local == pytest.approx(69878.5)
        assert result.total_gbp == pytest.approx(69878.5 / 215.0285, abs=0.05)

    def test_multi_leg_paris_then_tokyo(self, rates_db: dict, fx_db: dict) -> None:
        """Multi-currency aggregation."""
        legs = [
            TripLeg(
                city="Paris",
                country="France",
                arrive=datetime(2026, 6, 2, 14, 0),
                depart=datetime(2026, 6, 6, 18, 0),
            ),
            TripLeg(
                city="Tokyo",
                country="Japan",
                arrive=datetime(2026, 6, 8, 9, 0),
                depart=datetime(2026, 6, 10, 19, 0),
            ),
        ]
        result = calculate_per_diem(legs, rates_db, fx_db)
        assert len(result.lines) == 7  # 4 Paris + 3 Tokyo
        expected_gbp = (1266.0 / 1.1506) + (69878.5 / 215.0285)
        assert result.total_gbp == pytest.approx(expected_gbp, abs=0.05)
        currencies = {line.currency for line in result.lines}
        assert currencies == {"EUR", "JPY"}

    def test_unknown_city_raises(self, rates_db: dict, fx_db: dict) -> None:
        legs = [
            TripLeg(
                city="Atlantis",
                country="France",
                arrive=datetime(2026, 6, 2, 9, 0),
                depart=datetime(2026, 6, 2, 18, 0),
            )
        ]
        with pytest.raises(ValueError, match="Atlantis"):
            calculate_per_diem(legs, rates_db, fx_db)

    def test_unknown_country_raises(self, rates_db: dict, fx_db: dict) -> None:
        legs = [
            TripLeg(
                city="Atlantis",
                country="Atlantica",
                arrive=datetime(2026, 6, 2, 9, 0),
                depart=datetime(2026, 6, 2, 18, 0),
            )
        ]
        with pytest.raises(ValueError, match="Atlantica"):
            calculate_per_diem(legs, rates_db, fx_db)

    def test_separates_subsistence_and_accommodation(
        self, rates_db: dict, fx_db: dict
    ) -> None:
        """Result should split subsistence vs accommodation totals."""
        legs = [
            TripLeg(
                city="Paris",
                country="France",
                arrive=datetime(2026, 6, 2, 14, 0),
                depart=datetime(2026, 6, 6, 18, 0),
            )
        ]
        result = calculate_per_diem(legs, rates_db, fx_db)
        assert result.subsistence_gbp == pytest.approx(4 * 117.0 / 1.1506, abs=0.05)
        assert result.accommodation_gbp == pytest.approx(4 * 199.5 / 1.1506, abs=0.05)
        assert result.subsistence_gbp + result.accommodation_gbp == pytest.approx(
            result.total_gbp, abs=0.05
        )
