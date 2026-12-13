#!/usr/bin/env python3
"""
Build the "formula" dataset from the per-country calculators in tools/calc/ and
write data/formula.json + data/formula.js.

Each tools/calc/<country>.py module is a self-contained calculation from that
country's published tax rates (no third-party API). This is the canonical dataset
used by the website.

Add a country by dropping a new file in tools/calc/ — it's picked up automatically.

Usage:
    python3 tools/build_formula.py
"""
import datetime
import argparse
import importlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CALC_DIR = ROOT / "tools" / "calc"
FX_URL = "https://open.er-api.com/v6/latest/EUR"
SALARY_POINTS = list(range(20000, 600001, 5000))  # 20k..600k EUR, 5k step (117 points)

COUNTRY_CODES = {
    "Albania": "AL", "Austria": "AT", "Belgium": "BE", "Bulgaria": "BG",
    "Croatia": "HR", "Cyprus": "CY", "Czech Republic": "CZ", "Denmark": "DK",
    "Estonia": "EE", "Finland": "FI", "France": "FR", "Germany": "DE",
    "Greece": "GR", "Hungary": "HU", "Ireland": "IE", "Italy": "IT",
    "Latvia": "LV", "Lithuania": "LT", "Luxembourg": "LU", "Malta": "MT",
    "Moldova": "MD", "Montenegro": "ME", "Netherlands": "NL", "Norway": "NO",
    "Poland": "PL", "Portugal": "PT", "Romania": "RO", "Serbia": "RS",
    "Slovakia": "SK", "Slovenia": "SI", "Spain": "ES", "Sweden": "SE",
    "Switzerland": "CH", "Turkey": "TR", "Ukraine": "UA", "United Kingdom": "GB",
}
EU_COUNTRIES = {
    "Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czech Republic",
    "Denmark", "Estonia", "Finland", "France", "Germany", "Greece", "Hungary",
    "Ireland", "Italy", "Latvia", "Lithuania", "Luxembourg", "Malta",
    "Netherlands", "Poland", "Portugal", "Romania", "Slovakia", "Slovenia",
    "Spain", "Sweden",
}


def country_flag(country):
    """Return the regional-indicator flag for a canonical country name."""
    code = COUNTRY_CODES[country]
    return "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in code)


def load_country_modules():
    sys.path.insert(0, str(CALC_DIR))
    mods = []
    for f in sorted(CALC_DIR.glob("*.py")):
        if f.stem in ("engine", "__init__"):
            continue
        mods.append(importlib.import_module(f.stem))
    return mods


def fx_rates():
    try:
        with urllib.request.urlopen(FX_URL, timeout=30) as r:
            return json.load(r)  # full response: "rates" (EUR -> currency) + update times
    except Exception as e:  # network error, timeout, non-JSON body, ...
        print(f"  ! FX fetch failed: {e}", file=sys.stderr)
        return None


def fx_as_of(fx):
    """Clean date the FX rates were last published, e.g. '2026-06-24'."""
    raw = fx.get("time_last_update_utc")
    if not raw:
        return None
    try:
        return datetime.datetime.strptime(raw, "%a, %d %b %Y %H:%M:%S %z").date().isoformat()
    except ValueError:
        return None


CITY_OPTIONS = {
    "Spain": ("Madrid", "Barcelona", "Málaga"),
    "Croatia": ("Zagreb", "Split"),
    "Italy": ("Rome", "Milan"),
    "Switzerland": ("Bern", "Zürich"),
    "Turkey": ("Ankara", "Istanbul"),
    "United Kingdom": ("London", "Edinburgh"),
}
US_CAPITAL = "Washington, DC"


def locations(mods):
    from fetch_numbeo import LOCATIONS
    for module in mods:
        capital = LOCATIONS[module.NAME][0].replace("Kiev", "Kyiv")
        for i, city in enumerate(CITY_OPTIONS.get(module.NAME, (capital,))):
            yield module, city, i == 0


def us_entries():
    """Return browser dataset entries for the direct US calculator."""
    us_path = ROOT / "data" / "us.json"
    if not us_path.exists():
        return []
    us_doc = json.loads(us_path.read_text(encoding="utf-8"))
    year = us_doc.get("meta", {}).get("year")
    entries = []
    for c in us_doc["countries"]:
        entry = {k: c[k] for k in
                 ("name", "us", "flag", "currency", "costOfLiving", "costNote", "points",
                  "nativeCurrency", "nativePoints") if k in c}
        entry.setdefault("currency", "USD")
        entry.update(country="United States", city=c["name"], capital=c["name"] == US_CAPITAL)
        if year:
            entry["year"] = year
        entries.append(entry)
    return entries


def us_updated():
    """Return the refresh date recorded by the generated US dataset."""
    us_path = ROOT / "data" / "us.json"
    if not us_path.exists():
        return None
    return json.loads(us_path.read_text(encoding="utf-8")).get("meta", {}).get("fetched")


def us_fx_eur_usd():
    """Return the EUR->USD rate used for the bundled US fallback points."""
    us_path = ROOT / "data" / "us.json"
    if not us_path.exists():
        return None
    return json.loads(us_path.read_text(encoding="utf-8")).get("meta", {}).get("fxEurUsd")


def write_doc(doc):
    (ROOT / "data").mkdir(exist_ok=True)
    with open(ROOT / "data" / "formula.json", "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    with open(ROOT / "data" / "formula.js", "w", encoding="utf-8") as f:
        f.write("// AUTO-GENERATED from data/formula.json by tools/build_formula.py - do not edit.\n")
        f.write("window.SALARY_DATA_FORMULA = " + json.dumps(doc, ensure_ascii=False) + ";\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--us-only", action="store_true",
                        help="refresh US entries without rebuilding European FX conversions")
    parser.add_argument("--metadata-only", action="store_true",
                        help="refresh location metadata without recalculating salary points")
    args = parser.parse_args()
    if args.metadata_only:
        path = ROOT / "data" / "formula.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        modules = {m.NAME: m for m in load_country_modules()}
        for entry in doc["countries"]:
            if entry.get("us"):
                entry["currency"] = "USD"
                continue
            module = modules[entry["country"]]
            entry["currency"] = getattr(
                module, "BASE_CURRENCY", getattr(module, "CURRENCY", "EUR")
            )
        write_doc(doc)
        print(f"Updated currency metadata for {len(doc['countries'])} locations.")
        return
    if args.us_only:
        path = ROOT / "data" / "formula.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        entries = us_entries()
        doc["countries"] = [c for c in doc["countries"] if not c.get("us")] + entries
        doc["meta"]["usYear"] = entries[0].get("year") if entries else None
        doc["meta"]["usUpdated"] = us_updated()
        doc["meta"]["usFxEurUsd"] = us_fx_eur_usd()
        write_doc(doc)
        print(f"Wrote data/formula.json + .js with {len(entries)} refreshed US cities.")
        return

    mods = load_country_modules()
    need_fx = any(getattr(m, "CURRENCY", "EUR") != "EUR" for m in mods)
    fx = fx_rates() if need_fx else None
    if need_fx and fx is None:
        sys.exit("  Aborting: FX rates unavailable — data/formula.json left unchanged.")
    rates = fx["rates"] if fx else {}
    # Fail before writing if any currency we need is missing, rather than crashing
    # mid-loop with a KeyError or emitting a partial dataset.
    missing = sorted({getattr(m, "CURRENCY", "EUR") for m in mods
                      if getattr(m, "CURRENCY", "EUR") != "EUR"} - set(rates))
    if missing:
        sys.exit(f"  Aborting: FX response missing {missing} — data/formula.json left unchanged.")

    countries = []
    for m, city, capital in locations(mods):
        regional = m.NAME in CITY_OPTIONS and m.NAME != "Turkey"
        cur = getattr(m, "CURRENCY", "EUR")
        # work in the local currency (so caps/brackets are right), then to EUR
        rate = 1.0 if cur == "EUR" else rates[cur]  # EUR -> local
        points = []
        for gross_eur in SALARY_POINTS:
            # Apply the city schedule before rounding the EUR result.
            cost_loc, net_loc = (m.compute(gross_eur * rate, city) if regional
                                 else m.compute(gross_eur * rate))
            points.append({"gross": gross_eur,
                           "cost": round(cost_loc / rate),
                           "net": round(net_loc / rate)})
        entry = {
            "name": m.NAME if capital else f"{m.NAME} · {city}",
            "country": m.NAME, "city": city, "capital": capital,
            "year": getattr(m, "YEAR", None),
            "flag": country_flag(m.NAME),
            "eu": m.NAME in EU_COUNTRIES,
            "currency": getattr(m, "BASE_CURRENCY", cur),
            "points": points,
        }
        breakdown = getattr(m, "EMPLOYER_BREAKDOWN", None)
        if city == "Bern":
            breakdown = m.BERN_NOTE
        if breakdown:
            entry["costNote"] = breakdown
        countries.append(entry)
        p60 = next(p for p in points if p["gross"] == 60000)
        print(f"  {m.NAME} ({cur}, {getattr(m, 'YEAR', '?')}): "
              f"cost@60k EUR {p60['cost']}, net@60k EUR {p60['net']}")

    # The US cities (tools/calc_us.py -> data/us.json) are also a from-published-rates
    # calc, so they belong in this dataset too. They share one employer-cost shape.
    us_cities = us_entries()
    countries.extend(us_cities)
    if us_cities:
        print(f"  + {len(us_cities)} US cities from calc_us.py")

    doc = {
        "meta": {
            "title": "Formula salary calc (per-country, no vendor)",
            "source": "Computed from each country's published tax rates (tools/calc/*.py)",
            "currency": "EUR",
            "fetched": datetime.date.today().isoformat(),
            "fxAsOf": fx_as_of(fx) if fx else None,
            "rates": {m.CURRENCY: rates[m.CURRENCY] for m in mods if m.CURRENCY != "EUR"},
            "usYear": us_cities[0].get("year") if us_cities else None,
            "usUpdated": us_updated() if us_cities else None,
            "usFxEurUsd": us_fx_eur_usd() if us_cities else None,
            "provides": ["gross", "cost", "net"],
            "salaryPoints": SALARY_POINTS,
            "note": ("Independent ground truth from published rates. Single filer, no "
                     "personal deductions beyond the mandatory ones. Estimates for comparison."),
        },
        "countries": countries,
    }
    write_doc(doc)
    print(f"\nWrote data/formula.json + .js with {len(countries)} country(ies).")


if __name__ == "__main__":
    main()
