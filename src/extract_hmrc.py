"""Parse HMRC EIM05250 overseas subsistence rates page → structured dict.

Source: https://www.gov.uk/guidance/expenses-rates-for-employees-travelling-outside-the-uk

Output schema:
{
  "<Country>": {
    "currency": "<note line, e.g. 'All rates are in EUR (unless otherwise stated).'>",
    "cities": {
      "<City>": {
        "over_5_hours": float,
        "over_10_hours": float,
        "rate_24h": float,
        "room_rate": float,
        "breakfast": float,
        "lunch": float,
        "dinner": float,
        "other": float,
        "drinks": float,
        "hotel_to_office": float,
        "total_residual": float,
      }
    }
  }
}
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

HMRC_URL = "https://www.gov.uk/guidance/expenses-rates-for-employees-travelling-outside-the-uk"

# Map HMRC row labels to our normalised JSON keys.
_LABEL_MAP = {
    "over 5 hours": "over_5_hours",
    "over 10 hours": "over_10_hours",
    "24 hour rate": "rate_24h",
    "room rate": "room_rate",
    "breakfast": "breakfast",
    "lunch": "lunch",
    "dinner": "dinner",
    "other": "other",
    "drinks": "drinks",
    "hotel to office": "hotel_to_office",
    "total residual": "total_residual",
}


def parse_hmrc_page(html: str) -> dict:
    """Parse HMRC overseas rates HTML into the schema described in the module docstring."""
    soup = BeautifulSoup(html, "html.parser")
    rates: dict[str, dict] = {}
    current_country: str | None = None

    # Only walk inside the main content; ignore site chrome (Cookies banner h2, nav, etc.)
    content_root = soup.find("div", class_="govspeak") or soup.find("main") or soup
    for elem in content_root.find_all(["h3", "p", "h4", "table"]):
        if elem.name == "h3":
            label = elem.get_text(strip=True).rstrip(",").strip()
            # Skip single-letter section markers ('A', 'B', ..., 'Z') and empties.
            if len(label) <= 1 or label.startswith("Countries"):
                continue
            # Distinguish "City, Country" h3 (table follows directly) from "Country" h3
            # (a <p> currency note or <h4> city heading comes between).
            next_sibling = elem.find_next_sibling()
            is_city_style = (
                "," in label
                and next_sibling is not None
                and next_sibling.name == "table"
            )
            if is_city_style:
                city_part, country_part = label.split(",", 1)
                current_country = country_part.strip()
                rates.setdefault(current_country, {"currency": "", "cities": {}})
                rates[current_country]["cities"][city_part.strip()] = _parse_rate_table(next_sibling)
            else:
                current_country = label
                rates.setdefault(current_country, {"currency": "", "cities": {}})
        elif elem.name == "p" and current_country:
            text = elem.get_text(strip=True)
            if "rates are in" in text.lower():
                rates[current_country]["currency"] = text
        elif elem.name == "h4" and current_country:
            heading = elem.get_text(strip=True)
            table = elem.find_next("table")
            if table is None:
                continue
            parsed = _parse_rate_table(table)
            for city in _expand_city_heading(heading):
                rates[current_country]["cities"][city] = parsed

    # Drop countries that ended up with no cities (e.g., editorial-only sections).
    return {c: d for c, d in rates.items() if d["cities"]}


def _expand_city_heading(heading: str) -> list[str]:
    """Expand HMRC h4 heading into one or more canonical city names.

    Examples:
      'Berlin, Germany'                                     -> ['Berlin']
      'Mumbai (Bombay), India'                              -> ['Mumbai']
      'Rome and Naples, Italy'                              -> ['Rome', 'Naples']
      'Bologna, Florence, Genoa, Milan, Turin and Venice, Italy'
                                                            -> ['Bologna', ..., 'Venice']
      'Seoul (also applies to Ulsan, Busan...), Republic of Korea'
                                                            -> ['Seoul']
    """
    # 1) Strip parenthetical aliases first (may contain commas).
    without_parens = re.sub(r"\s*\([^)]*\)", "", heading)
    # 2) Drop trailing country (last comma-separated segment).
    parts = without_parens.rsplit(",", 1)
    cities_part = parts[0] if len(parts) == 2 else without_parens
    # 3) Replace ' and ' with comma, then split.
    cities_part = re.sub(r"\s+and\s+", ", ", cities_part)
    return [c.strip() for c in cities_part.split(",") if c.strip()]


def _parse_rate_table(table) -> dict:
    """Parse a 2-column Subsistence Type | Rate table."""
    result: dict[str, float] = {}
    for row in table.select("tbody tr"):
        cells = row.find_all("td")
        if len(cells) < 2:
            continue
        label = cells[0].get_text(strip=True).lower()
        value_text = cells[1].get_text(strip=True)
        key = _LABEL_MAP.get(label)
        if key is None:
            continue
        result[key] = _to_float(value_text)
    return result


def _to_float(s: str) -> float:
    """Extract leading numeric value from strings like '895.50 plus room rate', '1,200', '0 (included in room rate)'."""
    cleaned = s.replace(",", "").replace("£", "").strip()
    match = re.match(r"-?\d+(?:\.\d+)?", cleaned)
    return float(match.group(0)) if match else 0.0


def filter_to_whitelist(rates: dict, whitelist: set[str]) -> dict:
    """Keep only cities present in `whitelist`; drop countries left empty."""
    filtered: dict[str, dict] = {}
    for country, payload in rates.items():
        kept_cities = {city: data for city, data in payload["cities"].items() if city in whitelist}
        if kept_cities:
            filtered[country] = {"currency": payload["currency"], "cities": kept_cities}
    return filtered


def main() -> int:
    """Fetch HMRC page, filter to whitelist, write data/hmrc_rates_FY26.json."""
    import requests

    print(f"Fetching {HMRC_URL} ...")
    response = requests.get(HMRC_URL, timeout=30)
    response.raise_for_status()
    rates = parse_hmrc_page(response.text)
    print(f"Parsed {len(rates)} countries, {sum(len(c['cities']) for c in rates.values())} cities.")

    whitelist_path = Path("data/city_whitelist.txt")
    whitelist = {line.strip() for line in whitelist_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    filtered = filter_to_whitelist(rates, whitelist)
    matched = sum(len(c["cities"]) for c in filtered.values())
    print(f"Matched whitelist: {matched}/{len(whitelist)} cities, {len(filtered)} countries.")

    out_path = Path("data/hmrc_rates_FY26.json")
    out_path.write_text(json.dumps(filtered, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")

    # Report which whitelist cities did NOT match (for review).
    matched_set = {city for country in filtered.values() for city in country["cities"]}
    missing = whitelist - matched_set
    if missing:
        print(f"\nUnmatched whitelist cities ({len(missing)}): {sorted(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
