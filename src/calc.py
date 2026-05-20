"""Per-diem calculation engine for HMRC EIM05250 overseas scale rates.

Pipeline:
    TripLeg -> expand_to_daily_entries -> DailyChunk[]
    DailyChunk + city_rates + fx -> DailyLine[]
    sum(DailyLine[]) -> PerDiemResult
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, Sequence

RateBand = Literal["rate_24h", "over_10h", "over_5h", "none"]


@dataclass(frozen=True)
class TripLeg:
    city: str
    country: str
    arrive: datetime
    depart: datetime


@dataclass(frozen=True)
class DailyChunk:
    date: date
    city: str
    country: str
    hours: float
    band: RateBand
    includes_room: bool


@dataclass(frozen=True)
class DailyLine:
    date: date
    city: str
    country: str
    hours: float
    band: RateBand
    subsistence_local: float
    room_local: float
    total_local: float
    currency: str
    fx_rate: float
    total_gbp: float


@dataclass(frozen=True)
class PerDiemResult:
    lines: tuple[DailyLine, ...]
    total_gbp: float
    subsistence_gbp: float
    accommodation_gbp: float


def trip_duration_hours(arrive: datetime, depart: datetime) -> float:
    delta = depart - arrive
    seconds = delta.total_seconds()
    if seconds < 0:
        raise ValueError("depart must be on or after arrive")
    return seconds / 3600.0


def rate_band(hours: float) -> RateBand:
    if hours >= 24.0:
        return "rate_24h"
    if hours >= 10.0:
        return "over_10h"
    if hours >= 5.0:
        return "over_5h"
    return "none"


def expand_to_daily_entries(leg: TripLeg) -> tuple[DailyChunk, ...]:
    total = trip_duration_hours(leg.arrive, leg.depart)
    full_periods = int(total // 24)
    residual = total - full_periods * 24

    chunks: list[DailyChunk] = []
    cursor = leg.arrive
    for _ in range(full_periods):
        chunks.append(
            DailyChunk(
                date=cursor.date(),
                city=leg.city,
                country=leg.country,
                hours=24.0,
                band="rate_24h",
                includes_room=True,
            )
        )
        cursor += timedelta(hours=24)

    if residual >= 5.0:
        chunks.append(
            DailyChunk(
                date=cursor.date(),
                city=leg.city,
                country=leg.country,
                hours=round(residual, 2),
                band=rate_band(residual),
                includes_room=False,
            )
        )

    return tuple(chunks)


def _resolve_city_rates(rates_db: dict, country: str, city: str) -> dict:
    country_block = rates_db.get(country)
    if country_block is None:
        raise ValueError(f"No HMRC rates for country: {country}")
    cities = country_block.get("cities", {})
    city_rates = cities.get(city)
    if city_rates is None:
        raise ValueError(f"No HMRC rate for city: {city} (country: {country})")
    return city_rates


def _resolve_currency(fx_db: dict, country: str) -> tuple[str, float]:
    currency = fx_db.get("country_to_currency", {}).get(country)
    if currency is None:
        raise ValueError(f"No currency mapping for country: {country}")
    if currency == "GBP":
        return currency, 1.0
    fx = fx_db.get("rates", {}).get(currency)
    if fx is None:
        raise ValueError(f"No FX rate for currency: {currency}")
    return currency, float(fx)


def _subsistence_for_band(band: RateBand, city_rates: dict) -> float:
    if band == "rate_24h":
        return float(city_rates["rate_24h"])
    if band == "over_10h":
        return float(city_rates["over_10_hours"])
    if band == "over_5h":
        return float(city_rates["over_5_hours"])
    return 0.0


def calculate_per_diem(
    legs: Sequence[TripLeg],
    rates_db: dict,
    fx_db: dict,
) -> PerDiemResult:
    lines: list[DailyLine] = []

    for leg in legs:
        city_rates = _resolve_city_rates(rates_db, leg.country, leg.city)
        currency, fx = _resolve_currency(fx_db, leg.country)

        for chunk in expand_to_daily_entries(leg):
            if chunk.band == "none":
                continue
            subsistence_local = _subsistence_for_band(chunk.band, city_rates)
            room_local = float(city_rates["room_rate"]) if chunk.includes_room else 0.0
            total_local = subsistence_local + room_local
            total_gbp = round(total_local / fx, 2)
            lines.append(
                DailyLine(
                    date=chunk.date,
                    city=chunk.city,
                    country=chunk.country,
                    hours=chunk.hours,
                    band=chunk.band,
                    subsistence_local=subsistence_local,
                    room_local=room_local,
                    total_local=total_local,
                    currency=currency,
                    fx_rate=fx,
                    total_gbp=total_gbp,
                )
            )

    total_gbp = round(
        sum(line.total_local / line.fx_rate for line in lines), 2
    )
    subsistence_gbp = round(
        sum(line.subsistence_local / line.fx_rate for line in lines), 2
    )
    accommodation_gbp = round(
        sum(line.room_local / line.fx_rate for line in lines), 2
    )

    return PerDiemResult(
        lines=tuple(lines),
        total_gbp=total_gbp,
        subsistence_gbp=subsistence_gbp,
        accommodation_gbp=accommodation_gbp,
    )
