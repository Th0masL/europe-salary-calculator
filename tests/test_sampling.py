import datetime
import tempfile
from urllib.error import HTTPError
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import fetch_numbeo as living
from sampling import sample


class SamplingTests(unittest.TestCase):
    def test_linear_grid_stays_small(self):
        points = sample([20000, 25000], lambda g: (g, g * .8, None), 2)
        self.assertEqual(len(points), 2)
        self.assertIsNone(points[0]["social"])

    def test_kink_and_reverse_lookup(self):
        points = sample([20000, 25000], lambda g: (g, g - max(g - 22000, 0) * .5, 0), 1)
        self.assertEqual([p["gross"] for p in points], [20000, 22000, 25000])
        cliff = sample([20000, 25000], lambda g: (g, g - 900 * (g > 22000), 0), 1)
        self.assertTrue(all(b["net"] > a["net"] for a, b in zip(cliff, cliff[1:])))

    def test_breakdowns_and_grid(self):
        doc = json.loads((ROOT / "data/formula.json").read_text())
        for c in doc["countries"]:
            self.assertTrue(set(doc["meta"]["salaryPoints"]).issubset(p["gross"] for p in c["points"]))
            for p in c["points"] + c.get("nativePoints", []):
                if c["country"] == "Netherlands":
                    self.assertIsNone(p["social"])
                else:
                    self.assertTrue(0 <= p["social"] <= p["gross"], c["name"])

class LivingCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.today = datetime.datetime.now(living.UTC).date()
        self.http = self.enterContext(patch.object(living, "http"))
        self.enterContext(patch.multiple(living, OUT_JSON=root / "data.json", OUT_JS=root / "data.js",
                                         RETRY_FILE=root / "retry", DELAY=0))
        self.enterContext(patch.object(living, "log"))

    def test_refresh_only_dates_successes(self):
        old = {"Austria": 12000, "Estonia": 12000, "France": 12000}
        dates = {"Austria": (self.today - datetime.timedelta(days=89)).isoformat(),
                 "Estonia": (self.today - datetime.timedelta(days=90)).isoformat()}
        living.save(old, dates, {})
        self.http.side_effect = [OSError(), "ok"]
        with patch.object(living, "LOCATIONS", {key: (key, "EUR") for key in old}), \
                patch.object(living, "parse", return_value=(600, 600, 400)):
            living.main(["--authorized"])
        self.assertEqual(self.http.call_count, 2)
        doc = json.loads(living.OUT_JSON.read_text())
        self.assertEqual(doc["costOfLiving"], dict(old, Estonia=13200))
        self.assertEqual(doc["meta"]["updated"], dict(dates, Estonia=self.today.isoformat()))
        self.assertEqual(doc["components"]["Estonia"]["rentOutside"], 400)

    def test_rate_limit_blocks_force_but_not_manual_or_rebuild(self):
        self.http.side_effect = HTTPError("url", 429, "slow down", {"Retry-After": "3600"}, None)
        living.main(["--authorized"])
        living.main(["--authorized", "--force"])
        living.main(["--city", "Tallinn", "--record", "600", "700", "300"])
        living.main(["--rebuild"])
        self.assertEqual(self.http.call_count, 1)
        self.assertEqual(json.loads(living.OUT_JSON.read_text())["costOfLiving"], {"Estonia": 13200})

    def test_retry_dates(self):
        now = datetime.datetime(2026, 12, 13, tzinfo=living.UTC)
        self.assertEqual(living.retry_deadline("Fri, 1 Jan 2027 08:00:00 +0100", now).isoformat(),
                         "2027-01-01T07:00:00+00:00")
        self.assertEqual(living.retry_deadline(None, now), now + datetime.timedelta(days=1))

    def test_default_is_offline(self):
        living.main([])
        self.http.assert_not_called()

    def test_parse_distinct_rents(self):
        page = ('single person are &#8364;600.50</span>'
                '1 Bedroom Apartment in City Centre <span class="first_currency">1,200</span></tr>'
                '1 Bedroom Apartment Outside of City Centre <span class="first_currency">800</span></tr>')
        self.assertEqual(living.parse(page), (600.5, 1200, 800))
