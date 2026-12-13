"""Structural regression tests for the formula calculators and data pipeline."""

import importlib
import json
import math
import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CALC_DIR = ROOT / "tools" / "calc"
sys.path.insert(0, str(CALC_DIR))
sys.path.insert(0, str(ROOT / "tools"))

from engine import progressive  # noqa: E402
from validate_data import DATASETS, validate_dataset  # noqa: E402


class EngineTests(unittest.TestCase):
    def test_progressive_brackets(self):
        brackets = [(10_000, 0.10), (20_000, 0.20), (float("inf"), 0.30)]
        self.assertEqual(progressive(5_000, brackets), 500)
        self.assertEqual(progressive(15_000, brackets), 2_000)
        self.assertEqual(progressive(30_000, brackets), 6_000)


class USCalculatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.us = importlib.import_module("calc_us")

    def test_2026_federal_parameters_and_sources(self):
        self.assertEqual(self.us.YEAR, 2026)
        self.assertEqual(self.us.FED_STD_DEDUCTION, 16_100)
        self.assertEqual(self.us.SS_WAGE_BASE, 184_500)
        self.assertGreaterEqual(len(self.us.SOURCES), 10)

    def test_mandatory_state_leave_levies_are_included(self):
        washington = self.us.STATES["Washington"]
        self.assertGreater(self.us.configured_levies(100_000, washington, "employee"), 1_300)
        self.assertGreater(self.us.configured_levies(100_000, washington, "employer"), 300)
        dc = self.us.STATES["District of Columbia"]
        self.assertAlmostEqual(
            self.us.configured_levies(100_000, dc, "employer"), 750.0, places=2
        )

    def test_visible_us_cities(self):
        ny = self.us.STATES["New York"]
        self.assertAlmostEqual(self.us.local_tax(20_000, ny), 12_000 * .03078)
        self.assertAlmostEqual(self.us.state_income_tax(160_000, ny), 152_000 * .059)
        self.assertEqual(self.us.state_income_tax(15_000, self.us.STATES["District of Columbia"]), 0)
        self.assertAlmostEqual(self.us.state_income_tax(17_356, self.us.STATES["California"]), 114.56)

    def test_illinois_exemption_stops_above_income_limit(self):
        cfg = self.us.STATES["Illinois"]
        self.assertAlmostEqual(self.us.state_income_tax(250_000, cfg),
                               (250_000 - 2_925) * 0.0495, places=2)
        self.assertAlmostEqual(self.us.state_income_tax(250_001, cfg),
                               250_001 * 0.0495, places=2)

class CountryModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = [
            importlib.import_module(path.stem)
            for path in sorted(CALC_DIR.glob("*.py"))
            if path.stem not in {"engine", "__init__"}
        ]

    def test_expected_country_coverage_and_unique_names(self):
        self.assertEqual(len(self.modules), 36)
        names = [module.NAME for module in self.modules]
        self.assertEqual(len(names), len(set(names)))

    def test_module_contracts_and_financial_invariants(self):
        for module in self.modules:
            with self.subTest(country=module.NAME):
                self.assertIsInstance(module.NAME, str)
                self.assertIsInstance(module.CURRENCY, str)
                self.assertGreaterEqual(module.YEAR, 2025)

                # Non-euro modules use local-currency thresholds and caps, so use
                # representative local amounts rather than pretending these are EUR.
                gross_values = ((20_000, 60_000, 150_000)
                                if module.CURRENCY == "EUR"
                                else (1_000_000, 2_000_000, 3_000_000))
                results = [module.compute(gross) for gross in gross_values]

                for gross, (cost, net) in zip(gross_values, results):
                    self.assertTrue(math.isfinite(cost))
                    self.assertTrue(math.isfinite(net))
                    self.assertGreaterEqual(cost, gross)
                    self.assertGreaterEqual(net, 0)
                    self.assertLessEqual(net, gross)

                costs = [result[0] for result in results]
                nets = [result[1] for result in results]
                self.assertEqual(costs, sorted(costs))
                self.assertEqual(nets, sorted(nets))


class CorrectedCountryRegressionTests(unittest.TestCase):
    def assertAmountsAlmostEqual(self, actual, expected):
        self.assertAlmostEqual(actual[0], expected[0], places=2)
        self.assertAlmostEqual(actual[1], expected[1], places=2)

    def test_turkey_unincentivised_employer_rate(self):
        turkey = importlib.import_module("turkey")
        self.assertAmountsAlmostEqual(
            turkey.compute(5_000_000),
            (5_847_219.50, 3_082_633.67),
        )

    def test_ukraine_temporary_2026_usc_cap(self):
        ukraine = importlib.import_module("ukraine")
        self.assertAmountsAlmostEqual(
            ukraine.compute(3_000_000),
            (3_456_561.60, 2_310_000.00),
        )

    def test_bulgaria_split_year_contribution_ceiling(self):
        bulgaria = importlib.import_module("bulgaria")
        expected_base = 7 * 2_111.64 + 5 * 2_300
        cost, net = bulgaria.compute(60_000)
        self.assertAlmostEqual(cost, 60_000 + expected_base * 0.1902, places=2)
        employee = expected_base * 0.1378
        self.assertAlmostEqual(net, 60_000 - employee - 0.10 * (60_000 - employee), places=2)

    def test_portugal_2026_deduction_and_no_double_counted_fgs(self):
        portugal = importlib.import_module("portugal")
        self.assertAlmostEqual(portugal.SPECIFIC_DEDUCTION, 4_587.0902, places=4)
        self.assertAlmostEqual(portugal.compute(60_000)[0], 74_850.00, places=2)
        self.assertAlmostEqual(portugal.compute(60_000)[1], 38_794.05, places=2)

    def test_moldova_employee_side_and_exemption_boundary(self):
        moldova = importlib.import_module("moldova")
        self.assertAmountsAlmostEqual(
            moldova.compute(400_000),
            (496_000.00, 320_320.00),
        )
        gross_at_limit = moldova.ALLOWANCE_CAP / (1 - moldova.EE_HEALTH)
        _, net_below = moldova.compute(gross_at_limit - 0.01)
        _, net_at = moldova.compute(gross_at_limit)
        self.assertLess(net_at - net_below, -3_500)

    def test_malta_total_gross_tax_and_basic_wage_contributions(self):
        malta = importlib.import_module("malta")
        vectors = {
            20_000: (22_007.20, 16_451.04),
            60_000: (62_995.72, 45_491.64),
            100_000: (102_995.72, 71_491.64),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(malta.compute(gross), expected)

    def test_slovakia_income_dependent_allowance(self):
        slovakia = importlib.import_module("slovakia")
        cost, net = slovakia.compute(20_000)
        self.assertAlmostEqual(cost, 27_239.57, delta=0.05)
        self.assertAlmostEqual(net, 15_001.09, delta=0.02)

    def test_lithuania_npd_and_employer_component_caps(self):
        lithuania = importlib.import_module("lithuania")
        vectors = {
            20_000: (20_354.00, 13_288.74),
            60_000: (61_062.00, 36_300.00),
            200_000: (202_651.59, 118_544.05),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                actual = lithuania.compute(gross)
                self.assertAlmostEqual(actual[0], expected[0], delta=0.05)
                self.assertAlmostEqual(actual[1], expected[1], delta=0.05)

    def test_slovenia_deductible_contributions_and_regresses(self):
        slovenia = importlib.import_module("slovenia")
        vectors = {
            20_000: (25_642.82, 13_414.44),
            60_000: (72_482.82, 35_406.03),
            200_000: (236_422.82, 94_904.78),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                actual = slovenia.compute(gross)
                self.assertAlmostEqual(actual[0], expected[0], places=2)
                self.assertAlmostEqual(actual[1], expected[1], delta=0.01)

    def test_poland_high_income_solidarity_levy(self):
        poland = importlib.import_module("poland")
        # The annual approximation differs from monthly statutory rounding only
        # by grosze; the PLN 75,667 levy must be present at PLN 3 million.
        self.assertAlmostEqual(poland.compute(1_000_000)[1], 585_331.08, delta=0.50)
        self.assertAlmostEqual(poland.compute(3_000_000)[1], 1_660_754.11, delta=0.50)

    def test_montenegro_in_year_payroll_baseline(self):
        montenegro = importlib.import_module("montenegro")
        vectors = {
            20_000: (20_422.60, 16_376.00),
            60_000: (61_710.60, 46_176.00),
            600_000: (619_098.60, 448_476.00),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(montenegro.compute(gross), expected)

    def test_albania_personal_deduction_and_taxable_bands(self):
        albania = importlib.import_module("albania")
        vectors = {
            2_000_000: (2_334_000.00, 1_562_800.00),
            6_000_000: (6_437_548.80, 4_592_285.76),
            60_000_000: (61_355_548.80, 45_254_285.76),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(albania.compute(gross), expected)

    def test_latvia_solidarity_reconciliation(self):
        latvia = importlib.import_module("latvia")
        vectors = {
            20_000: (24_722.32, 15_018.50),
            200_000: (238_576.09, 134_990.65),
            600_000: (696_576.09, 389_500.65),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(latvia.compute(gross), expected)

    def test_denmark_separate_tax_bases_and_deductions(self):
        denmark = importlib.import_module("denmark")
        vectors = {
            150_000: (158_182.00, 112_137.54),
            750_000: (758_182.00, 476_138.28),
            4_500_000: (4_508_182.00, 2_116_702.40),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(denmark.compute(gross), expected)

    def test_finland_ordered_helsinki_tax_calculation(self):
        finland = importlib.import_module("finland")
        vectors = {
            20_000: (23_978.00, 18_083.50),
            60_000: (71_934.00, 42_379.24),
            600_000: (719_340.00, 317_842.58),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(finland.compute(gross), expected)

    def test_greece_age40_and_payment_level_efka(self):
        greece = importlib.import_module("greece")
        vectors = {
            20_000: (24_378.00, 15_631.28),
            200_000: (225_120.10, 113_075.42),
            600_000: (625_389.90, 336_982.72),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(greece.compute(gross), expected)

    def test_sweden_official_stockholm_tax_formulas(self):
        sweden = importlib.import_module("sweden")
        vectors = {
            200_000: (262_840.00, 171_894.00),
            1_000_000: (1_314_200.00, 680_954.00),
            6_000_000: (7_885_200.00, 3_149_954.00),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(sweden.compute(gross), expected)

    def test_switzerland_zurich_fixed_core_benchmark(self):
        switzerland = importlib.import_module("switzerland")
        vectors = {
            20_000: (21_485.00, 18_462.74),
            100_000: (110_638.00, 78_358.83),
            600_000: (642_793.20, 369_883.21),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(switzerland.compute(gross, "Zürich"), expected)

    def test_austria_vienna_payment_specific_calculation(self):
        austria = importlib.import_module("austria")
        vectors = {
            20_000: (26_048.57, 17_984.29),
            100_000: (129_189.40, 62_631.05),
            600_000: (672_139.40, 329_577.93),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                self.assertAmountsAlmostEqual(austria.compute(gross), expected)

    def test_france_deterministic_statutory_subtotal(self):
        france = importlib.import_module("france")
        vectors = {
            20_000: (20_622.40, 15_798.05),
            60_000: (84_618.97, 41_081.60),
            600_000: (802_975.32, 290_195.27),
        }
        for gross, expected in vectors.items():
            with self.subTest(gross=gross):
                actual = france.compute(gross)
                self.assertAlmostEqual(actual[0], expected[0], delta=0.02)
                self.assertAlmostEqual(actual[1], expected[1], delta=0.02)

    def test_remaining_material_country_rebuilds(self):
        vectors_by_country = {
            "belgium": {
                20_000: (20_000.00, 19_120.05),
                60_000: (73_931.89, 37_035.98),
                100_000: (123_219.81, 53_610.59),
                200_000: (246_439.63, 94_979.48),
                600_000: (687_567.00, 260_455.02),
            },
            "italy": {
                20_000: (27_324.15, 17_408.92),
                60_000: (81_972.44, 37_500.19),
                100_000: (136_620.74, 57_031.68),
                200_000: (255_128.45, 110_173.41),
                600_000: (708_371.41, 327_690.28),
            },
            "luxembourg": {
                20_000: (22_514.00, 17_992.00),
                60_000: (67_542.00, 44_104.21),
                100_000: (112_570.00, 63_786.21),
                200_000: (220_688.94, 115_356.09),
                600_000: (620_688.94, 327_234.09),
            },
            "spain": {
                20_000: (26_430.00, 16_828.65),
                60_000: (79_290.00, 42_183.56),
                100_000: (120_093.62, 65_227.27),
                200_000: (221_313.62, 122_090.47),
                600_000: (626_193.62, 343_688.51),
            },
        }
        for country, vectors in vectors_by_country.items():
            module = importlib.import_module(country)
            for gross, expected in vectors.items():
                with self.subTest(country=country, gross=gross):
                    actual = module.compute(gross, "Milan") if country == "italy" else module.compute(gross)
                    self.assertAmountsAlmostEqual(actual, expected)

    def test_final_representative_scenario_corrections(self):
        vectors_by_country = {
            "germany": {
                20_000: (24_260.00, 15_270.00),
                100_000: (118_108.63, 58_030.02),
                600_000: (618_259.13, 325_837.43),
            },
            "ireland": {
                20_000: (22_107.50, 18_974.10),
                100_000: (112_499.04, 63_320.34),
                600_000: (668_936.54, 302_132.84),
            },
            "netherlands": {
                20_000: (23_354.00, 19_453.00),
                100_000: (113_316.89, 62_711.00),
                600_000: (613_316.89, 313_068.00),
            },
        }
        for country, vectors in vectors_by_country.items():
            module = importlib.import_module(country)
            for gross, expected in vectors.items():
                with self.subTest(country=country, gross=gross):
                    actual = module.compute(gross)
                    self.assertAlmostEqual(actual[0], expected[0], delta=0.02)
                    self.assertAlmostEqual(actual[1], expected[1], delta=0.02)

    def test_final_local_currency_corrections(self):
        vectors_by_country = {
            "czechia": {
                500_000: (669_010.00, 397_831.00),
                2_500_000: (3_307_908.00, 1_817_479.00),
                15_000_000: (16_932_904.00, 10_879_984.00),
            },
            "norway": {
                200_000: (232_764.00, 184_800.00),
                1_000_000: (1_163_820.00, 694_130.35),
                6_000_000: (6_882_809.30, 3_328_802.35),
            },
            "serbia": {
                2_000_000: (2_303_000.00, 1_443_065.20),
                10_000_000: (11_332_266.76, 7_291_091.04),
                60_000_000: (61_332_266.76, 52_291_091.04),
            },
            "uk": {
                20_000: (22_249.39, 17_920.12),
                100_000: (114_249.41, 68_557.96),
                600_000: (689_249.40, 329_787.00),
            },
        }
        for country, vectors in vectors_by_country.items():
            module = importlib.import_module(country)
            for gross, expected in vectors.items():
                with self.subTest(country=country, gross=gross):
                    actual = module.compute(gross)
                    self.assertAlmostEqual(actual[0], expected[0], delta=0.02)
                    self.assertAlmostEqual(actual[1], expected[1], delta=0.02)


class GeneratedDataTests(unittest.TestCase):
    def test_city_coverage(self):
        rows = json.loads((ROOT / "data/formula.json").read_text())["countries"]
        living = json.loads((ROOT / "data/cost_of_living.json").read_text())["costOfLiving"]
        self.assertEqual(len({r["name"] for r in rows}), len(rows))
        groups = {}
        for row in rows:
            groups.setdefault(row["country"], []).append(row)
            self.assertGreater(living[row["name"]], 0)
        self.assertEqual(len(groups), 37)
        for country, cities in groups.items():
            if country == "United States":
                self.assertEqual(len(cities), 11)
                self.assertEqual([r["city"] for r in cities if r["capital"]], ["Washington, DC"])
            else:
                self.assertLessEqual(len(cities), 3, country)
            self.assertEqual(sum(r["capital"] for r in cities), 1, country)
        for country, expected in {
            "Spain": {"Madrid": 65227, "Barcelona": 63590, "Málaga": 63883},
            "Croatia": {"Zagreb": 61976, "Split": 63004},
            "Italy": {"Rome": 55641, "Milan": 57032},
        }.items():
            actual = {r["city"]: next(p["net"] for p in r["points"] if p["gross"] == 100000)
                      for r in groups[country]}
            self.assertEqual(actual, expected)
            self.assertTrue(groups[country][0]["capital"])

    def test_formula_range_and_5k_resolution(self):
        for dataset in ("formula", "us"):
            with self.subTest(dataset=dataset):
                path = ROOT / "data" / f"{dataset}.json"
                doc = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(doc["meta"]["salaryPoints"], list(range(20_000, 600_001, 5_000)))
                for country in doc["countries"]:
                    self.assertEqual(country["points"][0]["gross"], 20_000)
                    self.assertEqual(country["points"][-1]["gross"], 600_000)

    def test_formula_covers_200k_net_for_every_european_location(self):
        path = ROOT / "data" / "formula.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        for country in doc["countries"]:
            if country.get("us"):
                continue
            with self.subTest(country=country["name"]):
                nets = [point["net"] for point in country["points"]]
                self.assertLessEqual(nets[0], 200_000)
                self.assertGreaterEqual(nets[-1], 200_000)

    def test_formula_carries_its_own_location_metadata(self):
        path = ROOT / "data" / "formula.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        european = [country for country in doc["countries"] if not country.get("us") and country["capital"]]
        self.assertEqual(len(european), 36)
        self.assertEqual(sum(country.get("eu") is True for country in european), 27)
        for country in doc["countries"]:
            with self.subTest(country=country["name"]):
                self.assertTrue(country.get("flag"))
                self.assertRegex(country.get("currency", ""), r"^[A-Z]{3}$")
                if not country.get("us"):
                    self.assertIsInstance(country.get("eu"), bool)

        euro_locations = {country["name"] for country in doc["countries"]
                          if country.get("currency") == "EUR"}
        self.assertIn("Austria", euro_locations)
        self.assertIn("Montenegro", euro_locations)
        self.assertNotIn("Hungary", euro_locations)
        self.assertNotIn("Romania", euro_locations)

        self.assertGreater(doc["meta"].get("usFxEurUsd", 0), 0)
        for country in (country for country in doc["countries"] if country.get("us")):
            with self.subTest(native_currency=country["name"]):
                self.assertEqual(country.get("nativeCurrency"), "USD")
                self.assertEqual(len(country.get("nativePoints", [])), len(country["points"]))
                self.assertAlmostEqual(
                    country["nativePoints"][0]["gross"],
                    20_000 * doc["meta"]["usFxEurUsd"],
                    places=2,
                )

    def test_all_generated_datasets(self):
        errors = []
        for dataset in DATASETS:
            errors.extend(validate_dataset(dataset))
        self.assertEqual(errors, [], "\n".join(errors))


class SiteConfigurationTests(unittest.TestCase):
    def test_live_calculator_loads_formula_only(self):
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        deploy = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")

        self.assertIn('src="data/formula.js"', index)
        self.assertIn("window.SALARY_DATA_FORMULA", app)
        self.assertIn('id="euroOnly"', index)
        self.assertIn('currency === "EUR"', app)
        self.assertIn('class="currency-option" data-currency="USD"', index)
        self.assertIn('id="eurUsdRate"', index)
        self.assertNotIn('id="fxControl" hidden', index)
        self.assertIn('data-sort="costOfLiving"', index)
        self.assertIn('data-label="Cost of living"', app)
        self.assertIn('id="showLivingCosts"', index)
        self.assertIn("showLivingCosts: false", app)
        self.assertIn("data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A", app)
        self.assertIn("FX_REFRESH_MS = 24 * 60 * 60 * 1000", app)
        self.assertIn("Updated from ECB", app)
        self.assertIn('country.nativeCurrency === "USD"', app)
        self.assertIn("cp data/cost_of_living.js data/formula.js _site/data/", deploy)
        self.assertNotIn("cp data/*.js _site/data/", deploy)
        self.assertEqual(
            re.findall(r'<script src="(data/[^"]+\.js)"', index),
            ["data/cost_of_living.js", "data/formula.js"],
        )


if __name__ == "__main__":
    unittest.main()
