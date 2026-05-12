"""One-shot sanity check on the extracted JSON. Not part of pytest suite."""
import json
from pathlib import Path

data = json.loads(Path("data/hmrc_rates_FY26.json").read_text(encoding="utf-8"))
print(f"Countries: {len(data)}")
print(f"Total cities: {sum(len(c['cities']) for c in data.values())}")
print()
print("Country list:")
for c in sorted(data.keys()):
    cities = list(data[c]["cities"].keys())
    print(f"  {c}: {cities}")
print()

# Spot checks: confirm a few well-known cities have plausible numbers
for country, city in [("France", "Paris"), ("Japan", "Tokyo"), ("Singapore", "Singapore"), ("Italy", "Milan")]:
    if country in data and city in data[country]["cities"]:
        rec = data[country]["cities"][city]
        cur = data[country]["currency"][:80]
        print(f"{city} ({country}) [{cur}]")
        for k in ("over_5_hours", "over_10_hours", "rate_24h", "room_rate", "breakfast", "dinner", "total_residual"):
            print(f"  {k}: {rec.get(k, 'MISSING')}")
        print()
    else:
        print(f"MISSING: {city} in {country}")
