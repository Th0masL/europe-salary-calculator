# Annual salary comparison review

The live data covers 2026 (UK 2026/27). Keep the existing comparison available until
a consistent replacement is ready. Track proposals separately from enacted rules.
For example, the [Scottish 2027/28 schedule](https://www.gov.scot/publications/scottish-income-tax-rates-and-bands/pages/2027-to-2028/)
was still labelled proposed on 13 December 2026.

1. Copy the [research template](research/DOSSIER-TEMPLATE.md) for each country into
   the new year's research folder. Record official URLs, access dates, effective
   dates, local currencies and unresolved items. Include all cities and US states.
2. Check the single employee aged 40 with no dependants. Verify taxable bases,
   bracket boundaries, credits, employee and employer ceilings, regional taxes,
   payroll frequency and any midyear changes. Preserve the existing EUR comparison.
3. Calculate independent local-currency examples around each changed threshold and
   at low, middle and high salaries. Add regression cases before changing the models.
   Document estimates and exclusions. Update year labels, sources and review dates
   in modules, the US generator, documentation generator, README and website together.
4. Rebuild US data first, then European and combined data. Record FX dates. Refresh
   living costs separately. Check differences from last year at common gross salaries,
   isolating exchange movements from payroll changes.
5. Regenerate calculation pages. Run the Python tests, dataset validation, documentation
   check, JavaScript syntax check and browser tests listed in the README and CI.
   Confirm each capital, regional variant, reverse calculation and comparison delta.
6. Have the evidence and exceptions reviewed before publishing. Retain the previous
   release as a dated snapshot and document remaining assumptions in release notes.
