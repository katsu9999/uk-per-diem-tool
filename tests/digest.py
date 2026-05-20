"""One-shot digest of HMRC rates for common UK business-travel destinations."""
import json
from pathlib import Path

data = json.loads(Path("data/hmrc_rates_FY26.json").read_text(encoding="utf-8"))

# Build a flat list: (country, city, payload)
flat = []
for country, payload in data.items():
    for city, rec in payload["cities"].items():
        flat.append((country, city, payload["currency"], rec))

# Pick 12 strategically relevant destinations
picks = [
    "Paris", "Berlin", "Dusseldorf", "Brussels", "Amsterdam",
    "Geneva", "Tokyo", "Singapore", "Dubai", "New York",
    "Mumbai", "Seoul",
]

print(f"{'City':<14}{'Country':<22}{'Cur':<5}{'5h':>9}{'10h':>9}{'24h':>9}{'Room':>9}{'Total':>9}")
print("-" * 86)
for pick in picks:
    match = next((row for row in flat if row[1] == pick), None)
    if not match:
        print(f"{pick:<14}NOT FOUND")
        continue
    country, city, currency, rec = match
    # currency note like "All rates are in euros (unless otherwise stated)."
    cur_label = currency.replace("All rates are in", "").replace("(unless otherwise stated).", "").strip()
    cur_short = cur_label[:3].upper() if len(cur_label) >= 3 else cur_label
    print(f"{city:<14}{country:<22}{cur_short:<5}"
          f"{rec.get('over_5_hours', 0):>9.2f}"
          f"{rec.get('over_10_hours', 0):>9.2f}"
          f"{rec.get('rate_24h', 0):>9.2f}"
          f"{rec.get('room_rate', 0):>9.2f}"
          f"{rec.get('total_residual', 0):>9.2f}")
print()
print(f"Total: {sum(len(p['cities']) for p in data.values())} cities across {len(data)} countries.")
