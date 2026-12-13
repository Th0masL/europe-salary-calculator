#!/usr/bin/env python3
"""
Refresh annual cost-of-living estimates from current Numbeo data and write
data/cost_of_living.json + data/cost_of_living.js.

Method: for a single person in a 1-bedroom
apartment, annual cost = (single-person monthly costs excl. rent + 1-bed
average rent inside and outside the city centre) x 12, in EUR.

Request EUR directly. Keep previous values on failure and retry on the next run.

Usage:
    python3 tools/fetch_numbeo.py --help
"""
import argparse
import datetime
from email.utils import parsedate_to_datetime
import math
import html as htmlmod
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://www.numbeo.com/cost-of-living/in/{}"

HEADERS = {"User-Agent": "EuropeSalaryCalculator/1.0", "Accept-Language": "en-US"}
CACHE_DAYS = 90
RETRY_FILE = ROOT / ".numbeo-retry"
UTC = datetime.timezone.utc


def log(msg):
    print(msg, flush=True)  # flush so progress is visible live, not buffered

# location name -> (Numbeo city slug, local currency). European entries use the
# capital unless a specific city follows the country name.
LOCATIONS = {
    "Albania": ("Tirana", "ALL"), "Austria": ("Vienna", "EUR"),
    "Belgium": ("Brussels", "EUR"), "Bulgaria": ("Sofia", "EUR"),
    "Croatia": ("Zagreb", "EUR"), "Cyprus": ("Nicosia", "EUR"),
    "Czech Republic": ("Prague", "CZK"), "Denmark": ("Copenhagen", "DKK"),
    "Estonia": ("Tallinn", "EUR"), "Finland": ("Helsinki", "EUR"),
    "France": ("Paris", "EUR"), "Germany": ("Berlin", "EUR"),
    "Greece": ("Athens", "EUR"), "Hungary": ("Budapest", "HUF"),
    "Ireland": ("Dublin", "EUR"), "Italy": ("Rome", "EUR"),
    "Latvia": ("Riga", "EUR"), "Lithuania": ("Vilnius", "EUR"),
    "Luxembourg": ("Luxembourg", "EUR"), "Malta": ("Valletta", "EUR"),
    "Moldova": ("Chisinau", "MDL"), "Montenegro": ("Podgorica", "EUR"),
    "Netherlands": ("Amsterdam", "EUR"), "Norway": ("Oslo", "NOK"),
    "Poland": ("Warsaw", "PLN"), "Portugal": ("Lisbon", "EUR"),
    "Romania": ("Bucharest", "RON"), "Serbia": ("Belgrade", "RSD"),
    "Slovakia": ("Bratislava", "EUR"), "Slovenia": ("Ljubljana", "EUR"),
    "Spain": ("Madrid", "EUR"), "Sweden": ("Stockholm", "SEK"),
    "Switzerland": ("Bern", "CHF"), "Turkey": ("Ankara", "TRY"),
    "Spain · Barcelona": ("Barcelona", "EUR"), "Spain · Málaga": ("Malaga", "EUR"),
    "Croatia · Split": ("Split", "EUR"), "Italy · Milan": ("Milan", "EUR"),
    "Switzerland · Zürich": ("Zurich", "CHF"), "Turkey · Istanbul": ("Istanbul", "TRY"),
    "Ukraine": ("Kiev", "UAH"), "United Kingdom": ("London", "GBP"),
    "United Kingdom · Edinburgh": ("Edinburgh", "GBP"),
    "Seattle, WA": ("Seattle", "USD"), "San Francisco, CA": ("San-Francisco", "USD"),
    "New York, NY": ("New-York", "USD"), "Austin, TX": ("Austin", "USD"),
    "Atlanta, GA": ("Atlanta", "USD"), "Miami, FL": ("Miami", "USD"),
    "Chicago, IL": ("Chicago", "USD"), "Los Angeles, CA": ("Los-Angeles", "USD"),
    "Boston, MA": ("Boston", "USD"), "Washington, DC": ("Washington", "USD"),
    "Denver, CO": ("Denver", "USD"),
}


DELAY = 5.0  # seconds between Numbeo requests — be gentle; the IP gets blocked fast


def http(url):
    """Single attempt, no retries (we must not hammer Numbeo's rate limit)."""
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def num(s):
    return float(s.replace(",", ""))


def _rent(page, label):
    # Bound the search to the label's own table row (tempered `</tr>`) so a missing
    # value can't make `.*?` leak into the next row and grab a wrong number.
    m = re.search(label + r"(?:(?!</tr>).)*?first_currency\">\D*?([\d,]+(?:\.\d+)?)", page, re.S)
    return num(m.group(1)) if m else None


def parse(page):
    """Return (single_person_eur, centre_eur, outside_eur) or None if missing.

    Rent = the AVERAGE of the 1-bed city-centre and outside-of-centre rents (a
    balanced figure). Numbeo encodes currency symbols as HTML entities
    (€ = &#8364;), whose digits would corrupt the numbers — so unescape first.
    """
    page = htmlmod.unescape(page)
    s = re.search(r"single person are\D*?([\d,]+(?:\.\d+)?)", page)
    centre = _rent(page, "1 Bedroom Apartment in City Centre")
    outside = _rent(page, "1 Bedroom Apartment Outside of City Centre")
    if not s or centre is None or outside is None:
        return None
    return num(s.group(1)), centre, outside


OUT_JSON = ROOT / "data" / "cost_of_living.json"
OUT_JS = ROOT / "data" / "cost_of_living.js"


def save(result, dates, components):
    doc = {"meta": {"source": "Numbeo",
                    "method": "single person + avg(1-bed city-centre, outside-centre) rent, annual EUR",
                    "updated": dates},
           "components": components, "costOfLiving": result}
    OUT_JSON.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    OUT_JS.write_text(
        "// AUTO-GENERATED from data/cost_of_living.json by tools/fetch_numbeo.py - do not edit.\n"
        "window.COST_OF_LIVING = " + json.dumps(result, ensure_ascii=False) + ";\n"
        "window.LIVING_DATES = " + json.dumps(dates) + ";\n",
        encoding="utf-8")


def retry_deadline(header, now):
    """Retry-After may contain seconds or an HTTP date with a numeric offset."""
    try:
        value = (header or "").strip()
        if value.isdecimal():
            return now + datetime.timedelta(seconds=int(value))
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is not None and deadline > now:
            return deadline.astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        pass
    return now + datetime.timedelta(days=1)


def annual_cost(sample):
    if sample["currency"] != "EUR":
        raise ValueError("Expected EUR")
    expenses = sample["expenses"]
    centre, outside = sample["rentCentre"], sample["rentOutside"]
    if not all(math.isfinite(x) and x > 0 for x in (expenses, centre, outside)):
        raise ValueError("Expected positive monthly expenses and rents")
    return round((expenses + (centre + outside) / 2) * 12)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Maintain the quarterly living-cost cache.")
    parser.add_argument("limit", nargs="?", type=int, help="maximum number of requests")
    parser.add_argument("--city", help="location key or Numbeo slug, e.g. Estonia or Tallinn")
    parser.add_argument("--force", action="store_true", help="ignore sample age, respecting Retry-After")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--authorized", action="store_true",
                      help="fetch online only with prior written permission from Numbeo")
    mode.add_argument("--record", nargs=3, type=float, metavar=("EXPENSES", "CENTRE", "OUTSIDE"),
                      help="store one manual monthly EUR sample for --city")
    mode.add_argument("--rebuild", action="store_true", help="recalculate cached totals offline")
    args = parser.parse_args(argv)
    if args.record and not args.city:
        parser.error("--record requires --city")
    if args.limit is not None and args.limit < 1:
        parser.error("limit must be positive")

    doc = json.loads(OUT_JSON.read_text(encoding="utf-8")) if OUT_JSON.exists() else {}
    result = doc.get("costOfLiving", {})
    dates = doc.get("meta", {}).get("updated", {})
    components = doc.get("components", {})
    today = datetime.datetime.now(UTC).date()
    cutoff = (today - datetime.timedelta(days=CACHE_DAYS)).isoformat()
    names = [name for name, (slug, _) in LOCATIONS.items()
             if not args.city or args.city.casefold() in (name.casefold(), slug.casefold())]
    if not names or (args.city and len(names) != 1):
        parser.error("Choose a unique location name or slug from LOCATIONS")
    if args.rebuild:
        for name in names:
            if name in components:
                result[name] = annual_cost(components[name])
        save(result, dates, components)
        return

    pending = [name for name in names if args.force or args.record or
               name not in result or dates.get(name, "") <= cutoff]
    pending.sort(key=lambda name: dates.get(name, ""))
    log(f"{len(pending)}/{len(names)} locations due or explicitly selected")
    if not pending:
        return
    if not args.record:
        if RETRY_FILE.exists():
            deadline = datetime.datetime.fromisoformat(RETRY_FILE.read_text().strip())
            if deadline > datetime.datetime.now(UTC):
                log(f"Online refresh paused until {deadline.isoformat()}")
                return
        if not args.authorized:
            log("Offline status only. See --help for manual entry or authorized refresh.")
            return

    for index, name in enumerate(pending[:args.limit]):
        values = args.record
        if not values:
            if index:
                time.sleep(DELAY)
            slug = LOCATIONS[name][0]
            try:
                values = parse(http(URL.format(slug) + "?displayCurrency=EUR"))
            except urllib.error.HTTPError as error:
                if error.code == 429:
                    deadline = retry_deadline((error.headers or {}).get("Retry-After"),
                                              datetime.datetime.now(UTC))
                    RETRY_FILE.write_text(deadline.isoformat() + "\n")
                    log(f"HTTP 429. Online refresh paused until {deadline.isoformat()}")
                    return
                log(f"{name}: {error}. Keeping previous sample.")
                continue
            except (OSError, ValueError) as error:
                log(f"{name}: {error}. Keeping previous sample.")
                continue
        if not values:
            log(f"{name}: incomplete sample. Keeping previous values.")
            continue
        sample = dict(currency="EUR", expenses=values[0], rentCentre=values[1],
                      rentOutside=values[2], source="manual" if args.record else "Numbeo")
        try:
            annual = annual_cost(sample)
        except (ValueError, OverflowError) as error:
            if args.record:
                parser.error(str(error))
            log(f"{name}: invalid sample. Keeping previous values.")
            continue
        prev = result.get(name)
        if not args.record and prev and not 0.5 <= annual / prev <= 2:
            log(f"{name}: suspect €{annual}, retaining €{prev}")
            continue
        result[name] = annual
        dates[name] = today.isoformat()
        components[name] = sample
        save(result, dates, components)
        log(f"{name}: €{annual}/yr")


if __name__ == "__main__":
    main()
