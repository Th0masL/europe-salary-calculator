# 🇪🇺 Europe Salary Calculator

A simple static web page to compare **take-home pay** and the **real cost of
employment** for a salary across **36 European countries** and **11 US cities**.

The default view compares 37 capitals. Select **Show additional cities**
(`cities=1`) for Barcelona, Málaga, Split, Milan, Zürich, Istanbul, Edinburgh
and the other ten US cities. See the [December review](docs/research/2026/december-review.md)
for local tax assumptions, sources and outstanding checks.

**Country or city** accepts case-insensitive JavaScript regular expressions.
With **Show additional cities** enabled, `Barc|Paris|Chica` matches Barcelona,
Paris and Chicago. Use `^Paris$` for an exact match or `Malaga` for Málaga.
The EU and euro filters still apply.

👉 **Live:** https://th0masl.github.io/europe-salary-calculator/

It answers questions like:

- **“My employer will spend €100,000 total on me — where do I take home the most?”**
  Pick *Employer budget*, type `100,000`, and the table ranks every country by
  net pay (Bulgaria, Albania and Switzerland come out on top; France, Italy and
  Slovenia at the bottom).
- **“What does a €100,000 gross salary mean net, and what does it cost the employer?”**
  Pick *Gross salary*, type `100,000`, and each row shows the net take-home and
  the total employer cost.
- **“I want €50,000 net — which country is cheapest for my employer?”**
  Pick *Net pay* and sort by employer cost.

## Run locally

It's a dependency-free static site — just open it:

```bash
# simplest: double-click index.html, or
xdg-open index.html
```

Or serve it (also how to deploy to GitHub Pages):

```bash
python3 -m http.server 8000   # then visit http://localhost:8000
```

Select **Compare with** to see a signed difference against any location, even
one hidden by the current filters. Showing living costs adds a second difference
column comparing income after each city's expenses. For a fixed net target, the net difference is
zero by definition. Select a location name for deductions, employer extras,
the supported range if unavailable, and a link to the model.

The URL preserves the annual EUR amount, display settings, manual exchange
rate, filters (including the search expression), reference
and sorting. Example: `?mode=gross&amount=100000&ref=Estonia&q=Paris%7CTallinn`.
A live exchange rate may change between visits.

“Display results monthly” changes the presentation only; the entered amount and
shareable URL remain annual so switching the display cannot change the calculation.

## How it works

Each location has **total employer cost** and **employee net pay** at a few
gross-salary points. Those become `{gross, cost, net}` data points, which all
increase together. The calculator:

1. **Interpolates** linearly between the points to estimate any salary, and
2. **Inverts** the relationship, so you can fix the employer cost, the gross, or
   the target net and solve for the other two.

Amounts outside the generated range are not extrapolated; the affected row shows
`—`. The generated data covers €20,000–€600,000 gross with a €5,000 base grid and additional samples near thresholds.

### Calculation methodology — computed from published rates

The live calculator computes employer cost and net pay **from published tax
rates**, with no EOR vendor in the runtime calculation —
one self-contained Python module per country under `tools/calc/`, sharing
`tools/calc/engine.py`. European modules and the US city calculator use 2026 rules.

This is a **big-picture cross-country comparator**, not a payslip engine. Each
location uses one representative, documented employee/employer scenario so that
the table remains understandable and comparable. The project prioritizes material
tax, contribution, and employer-cost differences that can change the ranking; it
does not attempt to model every municipality, industry, pension election, family
status, payment pattern, or payroll-rounding edge case. Country-specific controls
are added only when their comparison value justifies the extra interface complexity.

The common European employee profile is **40 years old, single, with no children
or other dependants**. It assumes ordinary resident private-sector employment and
no youth, family, disability, newcomer, or other special personal relief. Where
location, employer class, insurance, pension, or payroll timing still matters, the
country module selects and names one representative scenario instead of adding a
country-specific control.

Each European module now has a linked clean-room primary-source dossier containing
the reasoning, official URLs, comparison findings, and caveats used during the 2026
integration pass. The per-module docstrings record the active scenario and the
generated calculation reference links the implementation directly to that dossier. A
completed dossier is not the same as a second independent review, which remains
explicitly tracked as pending. Coverage: **all 36 European
entries (27 EU + Montenegro + Albania, Moldova, Norway, Serbia, Switzerland, Turkey,
Ukraine, UK) + 11 US cities** and seven additional European cities, 54 locations in total.

The generated [calculation reference](docs/calculations/README.md) makes those
details easier to audit. It includes an index of tax years and currencies, a page
per European country, a shared US methodology, and a page for each US city. Pages
show assumptions, exact parameters or location configuration, executable logic,
representative outputs, and a verification checklist. The dated
[primary-source audit](docs/calculations/audits/2026-10-04-primary-source-audit.md)
records what has actually been independently checked and the discrepancies still
to investigate. CI checks that the generated reference is regenerated whenever an
implementation changes.

A recurring subtlety the formulas get right (and several vendor calculators get
wrong) is **whether employee social contributions are deductible from the
income-tax base** — it varies by country (e.g. Lithuania / Czechia *no*, Latvia /
Greece / Slovenia *yes*), so neighbours can't be assumed to match.

The generated comparison dataset uses EUR as its canonical internal unit. Non-euro formulas
with currency-denominated thresholds or caps (such as Poland, Denmark, Sweden and
Czechia) convert the EUR input to local currency for the calculation, then convert
the result back using FX rates fetched at build time (the FX date is shown in the
app). Currency-invariant percentage-only formulas may calculate directly in EUR;
eurozone countries also compute directly in EUR. Build with
`python3 tools/build_formula.py` → `data/formula.json` + `.js`; drop a new
`tools/calc/<country>.py` and it's picked up automatically.

The interface can display and accept amounts in either EUR or USD. It fetches the
latest daily EUR/USD reference rate directly from the ECB in the browser, caches
the last successful observation for 24 hours and for offline use, and falls back to the bundled
build-time rate. Users can enter and persist a manual rate, then return to the
latest ECB observation with one action. US curves retain native USD points, so an
updated EUR/USD rate rebases the US calculations instead of merely changing the
currency symbol. Other non-euro countries still use their documented build-time
FX conversions.

The **“After living costs”** column subtracts Numbeo's estimated annual cost of
living for a single person in the selected city (average of central and non-central
one-bedroom rents plus non-rent costs) — a rough proxy for purchasing power.

### US cities (🇺🇸)

The 11 US cities are Seattle→WA, San Francisco→CA, New York→NY,
Austin→TX, Atlanta→GA, Miami→FL, Chicago→IL, Los Angeles→CA, Boston→MA,
Washington→DC, Denver→CO. (Miami/Florida, like Texas and Washington, has no state
income tax — a strong high-take-home example.) Their figures are calculated
directly by `tools/calc_us.py`: 2026 federal brackets plus the standard deduction,
FICA (with the Social Security cap), and state income tax, including NYC local tax
for New York. Employer cost includes mandatory payroll taxes and configured state
paid-leave premiums for a representative larger employer; workers' compensation
and benefits are excluded. The model assumes a single filer taking the standard
deduction.

US employer cost is generally dominated by employer FICA, which tapers above the
Social Security cap; state unemployment and paid-leave charges vary by location.
Cost of living stays city-specific.

## Project layout

```
index.html                   # markup
styles.css                   # styling
app.js                       # interpolation + table rendering (vanilla JS)
data/
  us.json    / .js           # US: direct calc from published rates (11 cities, no EOR)
  formula.json   / .js       # per-country calc from published rates (build_formula.py)
  cost_of_living.json / .js  # current per-location living-cost estimates
docs/calculations/            # generated, auditable location calculation reference
tools/
  calc/                      # Calculation source: one module per country + engine.py
    engine.py                #   shared maths (progressive brackets, caps)
    <country>.py             #   36 European modules — compute(gross) -> (cost, net)
    country-data-prompt.md   #   reusable research prompt for gathering a country's rates
  build_formula.py           # build data/formula.json/.js from tools/calc/* (+ FX, + US)
  generate_calculation_docs.py # build/check the location calculation reference
  calc_us.py                 # US cost + net from published 2026 federal/state rates
  fetch_numbeo.py            # refresh cost-of-living from current Numbeo
```

The deployed `.js` files wrap the canonical JSON in browser globals so the page
works directly from `file://` without a server.

### Regenerating the data

```bash
# 1. US direct calculation from published rates
python3 tools/calc_us.py          # → data/us.json + .js

# 2. Calculation data — per-country modules plus the US data from step 1
python3 tools/build_formula.py    # → data/formula.json + .js  (fetches FX for non-euro)

# 3. Check living-cost cache status offline
python3 tools/fetch_numbeo.py

# 4. Validate the generated data
python3 tools/generate_calculation_docs.py
python3 tools/generate_calculation_docs.py --check
python3 tools/validate_data.py
python3 -m unittest discover -s tests -v
```

GitHub Actions runs the Python compilation, structural regression suite, dataset
validation, and JavaScript syntax check on every push and pull request. These
checks catch broken calculations and generated data, but they do not replace an
annual review of each jurisdiction's source rates.

### Maintenance and verification

Follow the [annual review procedure](docs/annual-review.md) before switching tax years.
Plan a quarterly refresh. Each location becomes due after 90 days. The default
command checks status offline. Successful samples store monthly EUR expenses
excluding rent, separate centre and outside rents, currency and source under
`components` in `data/cost_of_living.json`. Retrieval dates live in `meta.updated`.
Only annual totals and dates go to the browser. Older annual-only entries remain
usable until replaced. No background job runs on visitors' devices.

- Manual entry: `python3 tools/fetch_numbeo.py --city Tallinn --record 600 700 300`
  (example only, monthly EUR expenses, central rent, outside rent). This replaces
  the selected sample, including when fresh.
- Recalculate from cached components: `python3 tools/fetch_numbeo.py --rebuild`.
  This leaves dates and annual-only estimates unchanged.
- Online collection requires [Numbeo's prior written permission](https://www.numbeo.com/common/terms_of_use.jsp).
  Only if authorized, use `python3 tools/fetch_numbeo.py --authorized 5` for up
  to five requests, oldest first. Omit the batch size for all due locations.
  Use `--city Tallinn --force` to refresh a fresh sample explicitly.
- HTTP 429 immediately pauses online refreshes and saves the UTC retry deadline
  locally in the ignored `.numbeo-retry` file. The fallback is 24 hours if no
  usable deadline is supplied. Force respects the pause. Failed or suspect
  requests keep the previous data and dates.

Browser tests require Chrome and Playwright Core (CI installs it separately).
Run `npm install --no-save --ignore-scripts playwright-core@1.66.0` followed by
`node tests/browser.cjs`. Exchange-rate requests are simulated.

### Data shape

The metadata lists the base grid. Each location has its own points. The generator
checks €100 steps and adds points where interpolated cost, net or contributions
differ by over €35, provided the split preserves reverse lookup. Sharp drops
in take-home pay can still be smoothed. This tolerance is not an error guarantee.
Employee contributions are stored as `social`. Where inseparable from tax this
is null. The remaining deduction includes taxes, levies and credits and can be
negative for refundable credits.

```jsonc
{
  "name": "Austria",
  "flag": "🇦🇹",
  "eu": true,
  "year": 2026,
  "costNote": "Social security 20.38% (capped) + …",
  "points": [
    { "gross": 20000, "cost": 26049, "net": 17984, "social": 3038 },
    { "gross": 25000, "cost": 32534, "net": 21362, "social": 3798 },
    // …extra samples where necessary…
    { "gross": 600000, "cost": 672139, "net": 329578, "social": 17601 }
  ]
}
```

US cities carry `"us": true` and use the same €20,000–€600,000 grid, calculated
directly from federal, state, and city rules rather than a flat effective rate:

```jsonc
{
  "name": "Austin, TX",
  "flag": "🇺🇸",
  "us": true,
  "year": 2026,
  "costOfLiving": 35197,
  "points": [
    { "gross": 20000, "cost": 21781, "net": 17890, "social": 1530 },
    // …extra samples where necessary…
    { "gross": 600000, "cost": 619039, "net": 399491, "social": 22600 }
  ]
}
```

## ⚠️ Disclaimer

These figures are **estimates for comparison only**. They simplify personal
circumstances, marital status, children, regional taxes, optional benefits,
bonuses, and currency fluctuations, and the browser interpolates between generated
gross-salary points. **Do not use them as precise payroll or budgeting
figures.**

Country modules contain research notes and named sources, but most do not yet
contain a complete set of direct citations. See the primary-source audit above for
the current evidence status. Cost-of-living estimates are from Numbeo.
