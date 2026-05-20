# UK Per Diem — HMRC EIM05250 Calculator

A free, open-source, single-page calculator for UK business-trip per diem,
using **HMRC EIM05250 worldwide subsistence scale rates** (FY26) and the
official **HMRC monthly exchange rates** (May 2026).

- **Live app:** https://katsu9999.github.io/uk-per-diem-tool/
- **No sign-up, no tracking, no server.** All computation happens in your
  browser; nothing is uploaded.
- 44 cities across 24 countries.
- Single standalone `index.html` (~30 KB). Save it locally and it works
  offline.

> Status: **v0.1-beta** — feedback welcome via Issues.
> This tool is informational and **not tax advice**; confirm figures with
> your finance team.

## Why this exists

Every commercial expense-management SaaS (Zoho, Pleo, Spendesk, Payhawk,
Capture Expense, Rydoo, Klippa, Mobilexpense, Tripalti…) embeds HMRC
overseas scale rates inside a paid platform behind a sign-up wall. Outside
those, the UK options are:

- Ramp's free calculator — **US GSA only**, no UK.
- TripGain's calculator — India / generic regions, **no HMRC EIM05250**.
- GOV.UK itself — a table you have to look up and arithmetic by hand.

This project fills the gap: a free, no-account, OSS HMRC overseas
calculator that runs entirely in the browser.

## Features

- Enter one or more trip legs (country, city, arrive / depart datetimes).
- Automatic split into 24-hour periods + residual hours.
- Band detection: `rate_24h` (24h+), `over_10_hours` (10–24h), `over_5_hours`
  (5–10h), under 5h skipped per HMRC rules.
- Per-line and total in local currency **and GBP** using HMRC monthly FX.
- Subtotals for subsistence vs accommodation.
- Print / Save-as-PDF via your browser; print stylesheet hides input UI.

## Usage

### Hosted

Open https://katsu9999.github.io/uk-per-diem-tool/

### Local (offline)

1. Download [`docs/index.html`](docs/index.html).
2. Double-click to open it in any modern browser. Done.

## Development

The repository contains:

- `docs/index.html` — the published static page (served by GitHub Pages).
- `src/calc.py` — Python reference implementation with the same logic.
- `src/extract_hmrc.py` — scraper that produces `data/hmrc_rates_FY26.json`
  from the live GOV.UK page.
- `tests/` — pytest suite (42 tests).
- `data/` — the structured HMRC rates and the FY26 FX rates JSON.

### Setup

```bash
python -m venv .venv
source .venv/bin/activate          # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest                              # 42 passing
```

### Rebuilding the HTML

The static page embeds the JSON data inline. After updating
`data/hmrc_rates_FY26.json` or `data/fx_rates_FY26.json`, re-run the
build step (see `scripts/build.py` — coming soon) or copy the JSON into
the placeholders in `docs/index.html`.

## Sources

- [HMRC EIM05250 — Overseas scale rates table](https://www.gov.uk/hmrc-internal-manuals/employment-income-manual/eim05250)
- [Expenses rates for employees travelling outside the UK](https://www.gov.uk/guidance/expenses-rates-for-employees-travelling-outside-the-uk)
- [HMRC monthly currency exchange rates](https://www.trade-tariff.service.gov.uk/exchange_rates/monthly)

## License

[MIT](LICENSE). Built in the UK by a senior consultant who got tired of
re-doing the same Excel sheet every quarter. Issues and PRs welcome.
