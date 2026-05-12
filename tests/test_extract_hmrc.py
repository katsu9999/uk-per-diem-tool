"""Tests for HMRC EIM05250 page parser."""
from pathlib import Path

import pytest

from src.extract_hmrc import _expand_city_heading, filter_to_whitelist, parse_hmrc_page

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


def test_expand_simple_city_heading():
    assert _expand_city_heading("Berlin, Germany") == ["Berlin"]


def test_expand_strips_parenthetical_alias():
    assert _expand_city_heading("Mumbai (Bombay), India") == ["Mumbai"]


def test_expand_handles_and_separator():
    assert _expand_city_heading("Rome and Naples, Italy") == ["Rome", "Naples"]


def test_expand_handles_multi_city_with_and():
    result = _expand_city_heading("Bologna, Florence, Genoa, Milan, Turin and Venice, Italy")
    assert result == ["Bologna", "Florence", "Genoa", "Milan", "Turin", "Venice"]


def test_expand_strips_parens_with_internal_commas():
    result = _expand_city_heading(
        "Seoul (also applies to Ulsan, Busan, Daejon, Jeju Island and Daego), Republic of Korea"
    )
    assert result == ["Seoul"]


def test_parsed_italy_has_individual_milan_and_rome_entries(parsed):
    italy = parsed["Italy"]["cities"]
    assert "Milan" in italy
    assert "Rome" in italy
    # Multi-city headings share the same underlying rates
    assert italy["Milan"]["over_5_hours"] == italy["Florence"]["over_5_hours"]


def test_city_style_h3_is_attributed_to_correct_country(parsed):
    """h3 "Canberra, Australia" followed directly by a table should land Canberra under Australia,
    not create a phantom country named 'Canberra, Australia'."""
    assert "Canberra, Australia" not in parsed
    assert "Australia" in parsed
    assert "Canberra" in parsed["Australia"]["cities"]


def test_country_with_internal_comma_still_recognised(parsed):
    """h3 "Korea, Republic" is a country name (commas in country names exist),
    NOT a City, Country heading. Should appear as country."""
    # Either spelling is fine, as long as Seoul is attributed
    korea_keys = [c for c in parsed if "Korea" in c and "Republic" in c and "Democratic" not in c]
    assert korea_keys, f"South Korea country missing; got: {list(parsed.keys())}"
    south_korea = parsed[korea_keys[0]]
    assert "Seoul" in south_korea["cities"]


def test_parsed_india_has_mumbai_without_alias(parsed):
    india = parsed["India"]["cities"]
    assert "Mumbai" in india
    assert "Mumbai (Bombay)" not in india


def test_filter_drops_countries_with_no_whitelisted_cities():
    raw = {
        "France": {"currency": "EUR", "cities": {"Paris": {}}},
        "Madagascar": {"currency": "MGA", "cities": {"Antananarivo": {}}},
    }
    filtered = filter_to_whitelist(raw, {"Paris"})
    assert "Madagascar" not in filtered
