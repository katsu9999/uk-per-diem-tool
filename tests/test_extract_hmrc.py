"""Tests for HMRC EIM05250 page parser."""
from pathlib import Path

import pytest

from src.extract_hmrc import filter_to_whitelist, parse_hmrc_page

FIXTURE = Path(__file__).parent / "fixtures" / "sample_hmrc_page.html"


@pytest.fixture(scope="module")
def parsed():
    html = FIXTURE.read_text(encoding="utf-8")
    return parse_hmrc_page(html)


def test_parser_returns_dict_keyed_by_country(parsed):
    assert "Denmark" in parsed
    assert "Australia" in parsed


def test_each_country_has_currency_and_cities(parsed):
    denmark = parsed["Denmark"]
    assert "currency" in denmark
    assert "krone" in denmark["currency"].lower()
    assert "cities" in denmark
    assert "Copenhagen" in denmark["cities"]


def test_city_has_all_expected_rate_rows(parsed):
    copenhagen = parsed["Denmark"]["cities"]["Copenhagen"]
    expected_keys = {
        "over_5_hours",
        "over_10_hours",
        "rate_24h",
        "room_rate",
        "breakfast",
        "lunch",
        "dinner",
        "other",
        "drinks",
        "hotel_to_office",
        "total_residual",
    }
    assert expected_keys.issubset(copenhagen.keys()), (
        f"missing: {expected_keys - copenhagen.keys()}"
    )


def test_numeric_values_parsed_to_float(parsed):
    copenhagen = parsed["Denmark"]["cities"]["Copenhagen"]
    assert copenhagen["over_5_hours"] == 235.0
    assert copenhagen["over_10_hours"] == 683.0
    assert copenhagen["rate_24h"] == 895.50
    assert copenhagen["room_rate"] == 1200.0
    assert copenhagen["breakfast"] == 164.0
    assert copenhagen["total_residual"] == 895.50


def test_single_letter_section_headers_are_skipped(parsed):
    # h3 'A', 'B', 'C' etc. are section markers, not countries
    assert "A" not in parsed
    assert "D" not in parsed


def test_countries_include_alphabet_spread(parsed):
    # Sanity: at least 80 countries represented across A-Z
    assert len(parsed) >= 80, f"got only {len(parsed)} countries"


def test_filter_to_whitelist_keeps_only_listed_cities():
    raw = {
        "France": {"currency": "EUR", "cities": {"Paris": {"over_5_hours": 30}, "Marseille": {"over_5_hours": 25}}},
        "Spain": {"currency": "EUR", "cities": {"Madrid": {"over_5_hours": 20}}},
    }
    filtered = filter_to_whitelist(raw, {"Paris", "Madrid"})
    assert "Marseille" not in filtered["France"]["cities"]
    assert "Paris" in filtered["France"]["cities"]
    assert "Madrid" in filtered["Spain"]["cities"]


def test_filter_drops_countries_with_no_whitelisted_cities():
    raw = {
        "France": {"currency": "EUR", "cities": {"Paris": {}}},
        "Madagascar": {"currency": "MGA", "cities": {"Antananarivo": {}}},
    }
    filtered = filter_to_whitelist(raw, {"Paris"})
    assert "Madagascar" not in filtered
